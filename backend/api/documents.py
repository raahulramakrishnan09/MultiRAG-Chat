from flask import Blueprint, request, jsonify, g
from werkzeug.utils import secure_filename
from pathlib import Path
from backend.api.auth import token_required
from config.settings import settings, ConfidentialityLevel


documents_bp = Blueprint('documents', __name__, url_prefix='/api/documents')


@documents_bp.route('/upload', methods=['POST', 'OPTIONS'])
@token_required
def upload_document():
    """Upload a document"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        from ai.chatbot import ChatbotService
        chatbot_service = ChatbotService()
        
        # FIXED: Use g.current_user instead of request.current_user
        current_user = g.current_user
        
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        confidentiality = request.form.get('confidentiality')
        
        if not file or not file.filename:
            return jsonify({'error': 'No file selected'}), 400
        
        if not confidentiality:
            return jsonify({'error': 'Confidentiality level is required'}), 400
        
        if not file.filename.lower().endswith('.pdf'):
            return jsonify({'error': 'Only PDF files are allowed'}), 400
        
        try:
            conf_level = ConfidentialityLevel(confidentiality)
        except ValueError:
            return jsonify({'error': f'Invalid confidentiality level. Must be one of: {[level.value for level in ConfidentialityLevel]}'}), 400
        
        filename = secure_filename(file.filename)
        file_path = settings.DOCUMENTS_DIR / filename
        
        # Check if file already exists and modify name if needed
        if file_path.exists():
            base_name = file_path.stem
            extension = file_path.suffix
            counter = 1
            while file_path.exists():
                new_name = f"{base_name}_{counter}{extension}"
                file_path = settings.DOCUMENTS_DIR / new_name
                counter += 1
            filename = file_path.name
        
        # Save file
        try:
            file.save(str(file_path))
        except Exception as e:
            return jsonify({'error': f'Failed to save file: {str(e)}'}), 500
        
        # Process document through chatbot service
        is_successful, response_content = chatbot_service.upload_document(
            str(file_path),
            current_user['username'],
            conf_level
        )
        
        if is_successful:
            success_message = response_content
            return jsonify({
                'message': success_message, 
                'filename': filename,
                'confidentiality_level': conf_level.value,
                'uploaded_by': current_user['username']
            }), 201
        else:
            error_message = response_content
            # Clean up file if processing failed
            try:
                file_path.unlink()
            except Exception as cleanup_error:
                # Log cleanup error but don't change the main error message
                import logging
                logging.getLogger(__name__).error(f"Failed to cleanup file after processing error: {cleanup_error}")
            return jsonify({'error': error_message}), 400
            
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500


@documents_bp.route('/list', methods=['GET', 'OPTIONS'])
@token_required  
def list_user_documents():
    """List documents uploaded by current user"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        from ai.document_manager import DocumentMetadataManager
        
        # FIXED: Use g.current_user instead of request.current_user
        current_user = g.current_user
        
        doc_metadata = DocumentMetadataManager()
        metadata = doc_metadata._load_metadata()
        
        user_documents = []
        for doc_path, doc_info in metadata.get("documents", {}).items():
            if doc_info.get("uploaded_by") == current_user['username']:
                user_documents.append({
                    'filename': Path(doc_path).name,
                    'confidentiality_level': doc_info.get('confidentiality_level'),
                    'uploaded_at': doc_info.get('uploaded_at'),
                    'path': doc_path
                })
        
        return jsonify({
            'message': 'Documents retrieved successfully',
            'documents': user_documents,
            'count': len(user_documents),
            'username': current_user['username']
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500


@documents_bp.route('/health', methods=['GET', 'OPTIONS'])
def documents_health():
    """Health check for documents service"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Check if documents directory is accessible
        docs_dir_status = "ok" if settings.DOCUMENTS_DIR.exists() and settings.DOCUMENTS_DIR.is_dir() else "error"
        
        # Check if we can load document metadata
        metadata_status = "ok"
        document_count = 0
        try:
            from ai.document_manager import DocumentMetadataManager
            doc_metadata = DocumentMetadataManager()
            metadata = doc_metadata._load_metadata()
            document_count = len(metadata.get("documents", {}))
        except Exception as e:
            metadata_status = f"error: {str(e)[:100]}"
        
        overall_status = 'ok' if docs_dir_status == "ok" and metadata_status == "ok" else 'degraded'
        status_code = 200 if overall_status == 'ok' else 503
        
        return jsonify({
            'status': overall_status,
            'service': 'documents',
            'components': {
                'documents_directory': docs_dir_status,
                'metadata_system': metadata_status,
                'total_documents': document_count
            },
            'capabilities': {
                'file_upload': docs_dir_status == "ok",
                'document_processing': metadata_status == "ok",
                'supported_formats': ['PDF']
            }
        }), status_code
        
    except Exception as e:
        return jsonify({
            'status': 'error',
            'service': 'documents', 
            'error': str(e)
        }), 500