-- Revoke direct API execution of auth trigger function from anon and authenticated roles
revoke execute on function public.handle_new_user() from anon, authenticated, public;
