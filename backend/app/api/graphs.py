from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models.entities import Profile
from app.schemas.graph import (
    ActivityDay,
    GraphEdgeCreate,
    GraphEdgeRead,
    GraphEdgeUpdate,
    GraphNodeCreate,
    GraphNodeRead,
    GraphNodeUpdate,
    GraphPayload,
    NodeEvidenceRead,
    TimelineEvent,
)
from app.services.graph_service import GraphService

router = APIRouter(prefix="/api/v1", tags=["graph"])


@router.get("/conversations/{conversation_id}/graph", response_model=GraphPayload)
def get_conversation_graph(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).get_conversation_graph(current_user.id, conversation_id)


@router.get("/graph/global", response_model=GraphPayload)
def get_global_graph(
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).get_global_graph(current_user.id)


@router.get("/graph/timeline", response_model=List[TimelineEvent])
def get_knowledge_timeline(
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).get_timeline(current_user.id)


@router.get("/graph/activity", response_model=List[ActivityDay])
def get_activity_heatmap(
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).get_activity_heatmap(current_user.id)


@router.get("/graph/nodes/{node_id}/evidence", response_model=List[NodeEvidenceRead])
def get_node_evidence(
    node_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).get_node_evidence(current_user.id, node_id)


@router.post("/graph/nodes", response_model=GraphNodeRead, status_code=status.HTTP_201_CREATED)
def create_node(
    payload: GraphNodeCreate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).create_node_manual(current_user.id, payload)


@router.patch("/graph/nodes/{node_id}", response_model=GraphNodeRead)
def update_node(
    node_id: str,
    payload: GraphNodeUpdate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).update_node(current_user.id, node_id, payload)


@router.delete("/graph/nodes/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_node(
    node_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    GraphService(db=db).delete_node(current_user.id, node_id)


@router.post("/graph/edges", response_model=GraphEdgeRead, status_code=status.HTTP_201_CREATED)
def create_edge(
    payload: GraphEdgeCreate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).create_edge_manual(current_user.id, payload)


@router.patch("/graph/edges/{edge_id}", response_model=GraphEdgeRead)
def update_edge(
    edge_id: str,
    payload: GraphEdgeUpdate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).update_edge(current_user.id, edge_id, payload)


@router.delete("/graph/edges/{edge_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_edge(
    edge_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    GraphService(db=db).delete_edge(current_user.id, edge_id)


@router.post("/graph/proposals/{proposal_id}/accept")
def accept_proposal(
    proposal_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).decide_proposal(current_user.id, proposal_id, accept=True)


@router.post("/graph/proposals/{proposal_id}/reject")
def reject_proposal(
    proposal_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return GraphService(db=db).decide_proposal(current_user.id, proposal_id, accept=False)
