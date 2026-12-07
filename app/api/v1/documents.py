from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from app.api.deps import get_current_user, get_document_service, require_roles
from app.config.settings import settings
from app.models.rag_schemas import DocType, DocumentRead
from app.models.user import User
from app.services.document_service import DocumentService

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])

@router.post("", response_model=DocumentRead, status_code=201)
def upload_document(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=3, max_length=150),
    doc_type: DocType = Form(...),
    svc: DocumentService = Depends(get_document_service),
    user: User = Depends(require_roles("ops", "admin")),
):
    # Read at most limit+1 bytes so an oversized upload can't exhaust memory.
    data = file.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    return svc.upload(file.filename or "upload", data, title, doc_type, user.username)

@router.get("", response_model=list[DocumentRead], dependencies=[Depends(get_current_user)])
def list_documents(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    svc: DocumentService = Depends(get_document_service),
):
    return svc.list(limit, offset)

@router.delete("/{doc_id}", status_code=204)
def delete_document(
    doc_id: str,
    svc: DocumentService = Depends(get_document_service),
    user: User = Depends(require_roles("admin")),
):
    svc.delete(doc_id, user.username)
    return Response(status_code=204)