-- =============================================================================
-- Mnemos Initial Schema Migration
-- PostgreSQL + pgvector (extensions schema) + Full-Text Search + Hardened RLS
-- =============================================================================

create extension if not exists "vector" with schema extensions;

-- 1. PROFILES
create table if not exists public.profiles (
    id uuid primary key references auth.users(id) on delete cascade,
    email text not null unique,
    display_name text not null default '',
    preferences jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- 2. CONVERSATIONS
create table if not exists public.conversations (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    title text not null default 'Untitled conversation',
    summary text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_conversations_user_updated
    on public.conversations(user_id, updated_at desc);

-- 3. MESSAGES
create table if not exists public.messages (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid not null references public.conversations(id) on delete cascade,
    role text not null check (role in ('user', 'assistant', 'system')),
    content text not null,
    citations jsonb not null default '[]'::jsonb,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_messages_conversation_created
    on public.messages(conversation_id, created_at asc);

-- 4. DOCUMENTS
create table if not exists public.documents (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    title text not null,
    author text,
    source_type text not null check (source_type in ('pdf', 'txt', 'md', 'url')),
    source_url text,
    filename text,
    storage_path text,
    topics jsonb not null default '[]'::jsonb,
    processing_status text not null default 'pending'
        check (processing_status in ('pending', 'processing', 'completed', 'failed')),
    error_message text,
    chunk_count integer not null default 0,
    checksum text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, checksum)
);

create index if not exists idx_documents_user_created
    on public.documents(user_id, created_at desc);

create table if not exists public.conversation_documents (
    conversation_id uuid not null references public.conversations(id) on delete cascade,
    document_id uuid not null references public.documents(id) on delete cascade,
    attached_at timestamptz not null default now(),
    primary key (conversation_id, document_id)
);

create index if not exists idx_conversation_documents_document
    on public.conversation_documents(document_id);

-- 5. DOCUMENT CHUNKS (pgvector HNSW + FTS GIN)
create table if not exists public.document_chunks (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references public.documents(id) on delete cascade,
    user_id uuid not null references public.profiles(id) on delete cascade,
    content text not null,
    contextual_content text not null,
    page_number integer,
    section text,
    chunk_index integer not null,
    token_count integer not null default 0,
    embedding extensions.vector(768),
    fts tsvector generated always as (
        to_tsvector('english', coalesce(contextual_content, '') || ' ' || coalesce(content, ''))
    ) stored,
    created_at timestamptz not null default now()
);

create index if not exists idx_chunks_document
    on public.document_chunks(document_id, chunk_index);
create index if not exists idx_chunks_user
    on public.document_chunks(user_id);
create index if not exists idx_chunks_fts
    on public.document_chunks using gin(fts);
create index if not exists idx_chunks_embedding_hnsw
    on public.document_chunks using hnsw (embedding extensions.vector_cosine_ops);

-- 6. KNOWLEDGE GRAPH NODES
create table if not exists public.graph_nodes (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    conversation_id uuid references public.conversations(id) on delete set null,
    document_id uuid references public.documents(id) on delete set null,
    node_type text not null check (
        node_type in ('document', 'concept', 'discovery', 'personal_learning', 'question')
    ),
    label text not null,
    description text not null default '',
    status text not null default 'accepted'
        check (status in ('accepted', 'proposed', 'rejected')),
    origin text not null default 'source'
        check (origin in ('source', 'ai_inferred', 'user_authored')),
    confidence double precision not null default 0.9,
    position_x double precision,
    position_y double precision,
    embedding extensions.vector(768),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_graph_nodes_user
    on public.graph_nodes(user_id);
create index if not exists idx_graph_nodes_conversation
    on public.graph_nodes(conversation_id);
create index if not exists idx_graph_nodes_document
    on public.graph_nodes(document_id);
create index if not exists idx_graph_nodes_embedding_hnsw
    on public.graph_nodes using hnsw (embedding extensions.vector_cosine_ops);

-- 7. KNOWLEDGE GRAPH EDGES
create table if not exists public.graph_edges (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    conversation_id uuid references public.conversations(id) on delete set null,
    source_node_id uuid not null references public.graph_nodes(id) on delete cascade,
    target_node_id uuid not null references public.graph_nodes(id) on delete cascade,
    relationship_type text not null check (
        relationship_type in (
            'EXTRACTED_FROM', 'RELATED_TO', 'SUPPORTS', 'CONTRADICTS',
            'EXTENDS', 'SYNTHESIZES', 'INSPIRED_BY', 'RAISES_QUESTION',
            'MENTIONED_IN', 'DERIVED_FROM'
        )
    ),
    explanation text not null default '',
    confidence double precision not null default 0.85,
    status text not null default 'accepted'
        check (status in ('accepted', 'proposed', 'rejected')),
    created_at timestamptz not null default now(),
    unique (user_id, source_node_id, target_node_id, relationship_type)
);

create index if not exists idx_graph_edges_user
    on public.graph_edges(user_id);
create index if not exists idx_graph_edges_conversation
    on public.graph_edges(conversation_id);
create index if not exists idx_graph_edges_source
    on public.graph_edges(source_node_id);
create index if not exists idx_graph_edges_target
    on public.graph_edges(target_node_id);

-- 8. NODE EVIDENCE
create table if not exists public.node_evidence (
    id uuid primary key default gen_random_uuid(),
    node_id uuid not null references public.graph_nodes(id) on delete cascade,
    chunk_id uuid references public.document_chunks(id) on delete set null,
    message_id uuid references public.messages(id) on delete set null,
    evidence_type text not null default 'supporting'
        check (evidence_type in ('supporting', 'contradicting', 'origin', 'synthesis')),
    excerpt text not null,
    document_title text,
    page_number integer,
    created_at timestamptz not null default now()
);

create index if not exists idx_node_evidence_node
    on public.node_evidence(node_id);
create index if not exists idx_node_evidence_chunk
    on public.node_evidence(chunk_id);
create index if not exists idx_node_evidence_message
    on public.node_evidence(message_id);

-- 9. MEMORIES
create table if not exists public.memories (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    conversation_id uuid references public.conversations(id) on delete set null,
    memory_type text not null check (
        memory_type in ('conversation', 'preference', 'insight', 'question', 'interest')
    ),
    content text not null,
    embedding extensions.vector(768),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_memories_user
    on public.memories(user_id, memory_type);
create index if not exists idx_memories_conversation
    on public.memories(conversation_id);
create index if not exists idx_memories_embedding_hnsw
    on public.memories using hnsw (embedding extensions.vector_cosine_ops);

-- 10. RETRIEVAL LOGS
create table if not exists public.retrieval_logs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    conversation_id uuid references public.conversations(id) on delete set null,
    query text not null,
    rewritten_query text,
    strategy text not null default 'hybrid_contextual',
    retrieved_chunk_ids jsonb not null default '[]'::jsonb,
    latency_ms double precision not null default 0,
    created_at timestamptz not null default now()
);

create index if not exists idx_retrieval_logs_user
    on public.retrieval_logs(user_id, created_at desc);
create index if not exists idx_retrieval_logs_conversation
    on public.retrieval_logs(conversation_id);

-- 11. ROW LEVEL SECURITY (TO authenticated + initPlan + WITH CHECK)
alter table public.profiles enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.documents enable row level security;
alter table public.conversation_documents enable row level security;
alter table public.document_chunks enable row level security;
alter table public.graph_nodes enable row level security;
alter table public.graph_edges enable row level security;
alter table public.node_evidence enable row level security;
alter table public.memories enable row level security;
alter table public.retrieval_logs enable row level security;

create policy "Users manage own profile" on public.profiles
    for all to authenticated
    using ((select auth.uid()) = id)
    with check ((select auth.uid()) = id);

create policy "Users manage own conversations" on public.conversations
    for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

create policy "Users manage own messages" on public.messages
    for all to authenticated
    using (
        exists (
            select 1 from public.conversations c
            where c.id = messages.conversation_id and c.user_id = (select auth.uid())
        )
    )
    with check (
        exists (
            select 1 from public.conversations c
            where c.id = messages.conversation_id and c.user_id = (select auth.uid())
        )
    );

create policy "Users manage own documents" on public.documents
    for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

create policy "Users manage own conversation_documents" on public.conversation_documents
    for all to authenticated
    using (
        exists (
            select 1 from public.conversations c
            where c.id = conversation_documents.conversation_id and c.user_id = (select auth.uid())
        )
    )
    with check (
        exists (
            select 1 from public.conversations c
            where c.id = conversation_documents.conversation_id and c.user_id = (select auth.uid())
        )
    );

create policy "Users manage own document_chunks" on public.document_chunks
    for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

create policy "Users manage own graph_nodes" on public.graph_nodes
    for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

create policy "Users manage own graph_edges" on public.graph_edges
    for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

create policy "Users manage own node_evidence" on public.node_evidence
    for all to authenticated
    using (
        exists (
            select 1 from public.graph_nodes n
            where n.id = node_evidence.node_id and n.user_id = (select auth.uid())
        )
    )
    with check (
        exists (
            select 1 from public.graph_nodes n
            where n.id = node_evidence.node_id and n.user_id = (select auth.uid())
        )
    );

create policy "Users manage own memories" on public.memories
    for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

create policy "Users manage own retrieval_logs" on public.retrieval_logs
    for all to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

-- 12. AUTH USER -> PROFILE TRIGGER (hardened search_path & execute privileges)
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    insert into public.profiles (id, email, display_name)
    values (
        new.id,
        new.email,
        coalesce(new.raw_user_meta_data->>'display_name', split_part(new.email, '@', 1))
    )
    on conflict (id) do nothing;
    return new;
end;
$$;

revoke all on function public.handle_new_user() from public;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute procedure public.handle_new_user();

-- 13. PRIVATE STORAGE BUCKET FOR UPLOADED DOCUMENTS
insert into storage.buckets (id, name, public, file_size_limit)
values ('mnemos-documents', 'mnemos-documents', false, 26214400)
on conflict (id) do nothing;

create policy "Users read own mnemos documents" on storage.objects
    for select to authenticated
    using (
        bucket_id = 'mnemos-documents'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

create policy "Users upload own mnemos documents" on storage.objects
    for insert to authenticated
    with check (
        bucket_id = 'mnemos-documents'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

create policy "Users update own mnemos documents" on storage.objects
    for update to authenticated
    using (
        bucket_id = 'mnemos-documents'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    )
    with check (
        bucket_id = 'mnemos-documents'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

create policy "Users delete own mnemos documents" on storage.objects
    for delete to authenticated
    using (
        bucket_id = 'mnemos-documents'
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );
