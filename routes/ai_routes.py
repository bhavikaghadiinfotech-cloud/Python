from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from openai import OpenAI
from sqlalchemy.orm import Session

from auth import get_current_user
from config import OPENAI_API_KEY, OPENAI_MODEL
from database import get_db
from models import (
    AIChatConversation,
    AIChatFolder,
    AIChatMessage,
    AdminUser,
)
from schemas import (
    ChatRequest,
    ConversationRequest,
    ConversationUpdateRequest,
    FolderRequest,
)

router = APIRouter(prefix="/api/ai", tags=["AI Chat"])


def serialize_folder(item: AIChatFolder):
    return {
        "id": item.id,
        "name": item.name,
        "created_at": (
            item.created_at.isoformat()
            if item.created_at
            else None
        ),
    }


def serialize_conversation(
    item: AIChatConversation,
):
    return {
        "id": item.id,
        "folder_id": item.folder_id,
        "title": item.title,
        "created_at": (
            item.created_at.isoformat()
            if item.created_at
            else None
        ),
        "updated_at": (
            item.updated_at.isoformat()
            if item.updated_at
            else None
        ),
    }


def serialize_message(item: AIChatMessage):
    return {
        "id": item.id,
        "conversation_id": item.conversation_id,
        "role": item.role,
        "content": item.content,
        "created_at": (
            item.created_at.isoformat()
            if item.created_at
            else None
        ),
    }


def get_user_folder_or_404(
    folder_id: int,
    user_id: int,
    db: Session,
):
    folder = (
        db.query(AIChatFolder)
        .filter(
            AIChatFolder.id == folder_id,
            AIChatFolder.user_id == user_id,
        )
        .first()
    )

    if not folder:
        raise HTTPException(
            status_code=404,
            detail="Folder not found",
        )

    return folder


def get_user_conversation_or_404(
    conversation_id: int,
    user_id: int,
    db: Session,
):
    conversation = (
        db.query(AIChatConversation)
        .filter(
            AIChatConversation.id == conversation_id,
            AIChatConversation.user_id == user_id,
        )
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    return conversation


@router.get("/folders")
def list_ai_folders(
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folders = (
        db.query(AIChatFolder)
        .filter(
            AIChatFolder.user_id == current_user.id
        )
        .order_by(AIChatFolder.name.asc())
        .all()
    )

    return [
        serialize_folder(folder)
        for folder in folders
    ]


@router.post("/folders")
def create_ai_folder(
    payload: FolderRequest,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()

    if not name:
        raise HTTPException(
            status_code=422,
            detail="Folder name is required",
        )

    folder = AIChatFolder(
        user_id=current_user.id,
        name=name[:150],
    )

    db.add(folder)
    db.commit()
    db.refresh(folder)

    return serialize_folder(folder)


@router.put("/folders/{folder_id}")
def rename_ai_folder(
    folder_id: int,
    payload: FolderRequest,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folder = get_user_folder_or_404(
        folder_id,
        current_user.id,
        db,
    )

    name = payload.name.strip()

    if not name:
        raise HTTPException(
            status_code=422,
            detail="Folder name is required",
        )

    folder.name = name[:150]

    db.commit()
    db.refresh(folder)

    return serialize_folder(folder)


@router.delete("/folders/{folder_id}")
def delete_ai_folder(
    folder_id: int,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folder = get_user_folder_or_404(
        folder_id,
        current_user.id,
        db,
    )

    (
        db.query(AIChatConversation)
        .filter(
            AIChatConversation.user_id == current_user.id,
            AIChatConversation.folder_id == folder.id,
        )
        .update(
            {
                AIChatConversation.folder_id: None,
                AIChatConversation.updated_at: datetime.now(
                    timezone.utc
                ),
            },
            synchronize_session=False,
        )
    )

    db.delete(folder)
    db.commit()

    return {
        "message": (
            "Folder deleted. Chats were moved to Unfiled."
        )
    }


@router.get("/conversations")
def list_ai_conversations(
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(AIChatConversation)
        .filter(
            AIChatConversation.user_id == current_user.id
        )
        .order_by(
            AIChatConversation.updated_at.desc()
        )
        .all()
    )

    return [
        serialize_conversation(item)
        for item in items
    ]


@router.post("/conversations")
def create_ai_conversation(
    payload: ConversationRequest,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.folder_id is not None:
        get_user_folder_or_404(
            payload.folder_id,
            current_user.id,
            db,
        )

    title = (
        payload.title.strip()
        or "New Chat"
    )

    conversation = AIChatConversation(
        user_id=current_user.id,
        folder_id=payload.folder_id,
        title=title[:255],
        updated_at=datetime.now(timezone.utc),
    )

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return serialize_conversation(conversation)


@router.get("/conversations/{conversation_id}")
def get_ai_conversation(
    conversation_id: int,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = get_user_conversation_or_404(
        conversation_id,
        current_user.id,
        db,
    )

    messages = (
        db.query(AIChatMessage)
        .filter(
            AIChatMessage.conversation_id == conversation.id,
            AIChatMessage.user_id == current_user.id,
        )
        .order_by(AIChatMessage.id.asc())
        .all()
    )

    return {
        "conversation": serialize_conversation(
            conversation
        ),
        "messages": [
            serialize_message(message)
            for message in messages
        ],
    }


@router.put("/conversations/{conversation_id}")
def update_ai_conversation(
    conversation_id: int,
    payload: ConversationUpdateRequest,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = get_user_conversation_or_404(
        conversation_id,
        current_user.id,
        db,
    )

    if payload.title is not None:
        title = payload.title.strip()

        if not title:
            raise HTTPException(
                status_code=422,
                detail="Conversation title cannot be empty",
            )

        conversation.title = title[:255]

    if payload.remove_from_folder:
        conversation.folder_id = None

    elif payload.folder_id is not None:
        get_user_folder_or_404(
            payload.folder_id,
            current_user.id,
            db,
        )

        conversation.folder_id = (
            payload.folder_id
        )

    conversation.updated_at = datetime.now(
        timezone.utc
    )

    db.commit()
    db.refresh(conversation)

    return serialize_conversation(conversation)


@router.delete("/conversations/{conversation_id}")
def delete_ai_conversation(
    conversation_id: int,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = get_user_conversation_or_404(
        conversation_id,
        current_user.id,
        db,
    )

    (
        db.query(AIChatMessage)
        .filter(
            AIChatMessage.conversation_id == conversation.id,
            AIChatMessage.user_id == current_user.id,
        )
        .delete(
            synchronize_session=False
        )
    )

    db.delete(conversation)
    db.commit()

    return {
        "message": "Conversation deleted successfully"
    }


@router.post("/conversations/{conversation_id}/chat")
def ai_chat(
    conversation_id: int,
    payload: ChatRequest,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = get_user_conversation_or_404(
        conversation_id,
        current_user.id,
        db,
    )

    message = payload.message.strip()

    if not message:
        raise HTTPException(
            status_code=422,
            detail="Message is required",
        )

    if not OPENAI_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="OPENAI_API_KEY is missing",
        )

    existing_message_count = (
        db.query(AIChatMessage)
        .filter(
            AIChatMessage.conversation_id
            == conversation.id,
            AIChatMessage.user_id
            == current_user.id,
        )
        .count()
    )

    user_message = AIChatMessage(
        conversation_id=conversation.id,
        user_id=current_user.id,
        role="user",
        content=message[:8000],
    )

    db.add(user_message)

    if (
        existing_message_count == 0
        and conversation.title == "New Chat"
    ):
        clean_title = " ".join(
            message.split()
        )

        conversation.title = (
            clean_title[:60]
            + (
                "..."
                if len(clean_title) > 60
                else ""
            )
        )

    conversation.updated_at = datetime.now(
        timezone.utc
    )

    db.commit()
    db.refresh(user_message)
    db.refresh(conversation)

    messages = (
        db.query(AIChatMessage)
        .filter(
            AIChatMessage.conversation_id
            == conversation.id,
            AIChatMessage.user_id
            == current_user.id,
        )
        .order_by(AIChatMessage.id.asc())
        .all()
    )

    recent_messages = messages[-20:]

    openai_input = [
        {
            "role": item.role,
            "content": item.content,
        }
        for item in recent_messages
        if item.role in {"user", "assistant"}
        and item.content.strip()
    ]

    try:
        client = OpenAI(
            api_key=OPENAI_API_KEY
        )

        response = client.responses.create(
            model=OPENAI_MODEL,
            instructions=(
                "You are the NovaStore AI assistant. "
                "Answer clearly and concisely."
            ),
            input=openai_input,
        )

        answer = (
            response.output_text or ""
        ).strip()

        if not answer:
            raise HTTPException(
                status_code=502,
                detail="AI returned an empty response",
            )

    except HTTPException:
        raise

    except Exception as exc:
        print(
            f"OpenAI API error: {exc}"
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "Unable to get a response "
                "from the AI service"
            ),
        )

    assistant_message = AIChatMessage(
        conversation_id=conversation.id,
        user_id=current_user.id,
        role="assistant",
        content=answer,
    )

    db.add(assistant_message)

    conversation.updated_at = datetime.now(
        timezone.utc
    )

    db.commit()
    db.refresh(assistant_message)
    db.refresh(conversation)

    return {
        "response": answer,
        "conversation": serialize_conversation(
            conversation
        ),
        "message": serialize_message(
            assistant_message
        ),
    }
