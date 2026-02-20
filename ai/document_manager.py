import json
import datetime
import os
import logging
import warnings
from typing import Optional, Tuple, Dict
from pathlib import Path

# CRITICAL: Set environment variables BEFORE any ChromaDB imports to prevent telemetry errors
os.environ['ANONYMIZED_TELEMETRY'] = 'False'
os.environ['CHROMA_DB_TELEMETRY_OPTOUT'] = 'True'
os.environ['CHROMA_TELEMETRY_OPTOUT'] = 'True'

# Suppress warnings before imports
warnings.filterwarnings("ignore", category=UserWarning, module="pypdf")
warnings.filterwarnings("ignore", message=".*wrong pointing object.*")
warnings.filterwarnings("ignore", message=".*Ignoring wrong pointing object.*")

from langchain_community.document_loaders import PyPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings

# REFACTOR: Import Chroma from new langchain-chroma package instead of langchain.vectorstores
# This is required for LangChain 1.0 compatibility
from langchain_chroma import Chroma

from config.settings import settings, ConfidentialityLevel
from backend.models.user import UserManager

logger = logging.getLogger(__name__)

class DocumentMetadataManager:
    """Manages document metadata storage and retrieval"""
    
    def __init__(self):
        self.db_path = settings.DOCUMENTS_DB
        self._init_db()

    def _init_db(self):
        """Initialize the document metadata database"""
        if not self.db_path.exists():
            # Ensure parent directory exists
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.db_path, "w", encoding='utf-8') as f:
                json.dump({"documents": {}}, f, indent=2)

    def _load_metadata(self) -> Dict:
        """Load document metadata with error handling"""
        try:
            with open(self.db_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            logger.warning(f"Metadata file issue, reinitializing: {e}")
            # If file doesn't exist or is corrupted, reinitialize
            self._init_db()
            with open(self.db_path, 'r', encoding='utf-8') as f:
                return json.load(f)

    def _save_metadata(self, metadata: Dict):
        """Save document metadata with atomic write"""
        try:
            # Write to temp file first for atomic operation
            temp_path = self.db_path.with_suffix('.tmp')
            with open(temp_path, "w", encoding='utf-8') as f:
                json.dump(metadata, f, indent=2, ensure_ascii=False)
            
            # Atomic rename
            if self.db_path.exists():
                self.db_path.unlink()
            temp_path.rename(self.db_path)
            
        except Exception as e:
            # Clean up temp file if it exists
            temp_path = self.db_path.with_suffix('.tmp')
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except:
                    pass
            raise e

    def add_document(self, doc_path: str, confidentiality_level: ConfidentialityLevel, uploaded_by: str) -> None:
        """Add document metadata"""
        metadata = self._load_metadata()
        
        metadata["documents"][doc_path] = {
            "confidentiality_level": confidentiality_level.value,
            "uploaded_by": uploaded_by,
            "uploaded_at": datetime.datetime.now().isoformat(),
            "last_modified": datetime.datetime.now().isoformat()
        }
        
        self._save_metadata(metadata)

    def get_document_level(self, doc_path: str) -> Optional[ConfidentialityLevel]:
        """Get document confidentiality level"""
        metadata = self._load_metadata()
        if doc_path in metadata["documents"]:
            try:
                return ConfidentialityLevel(metadata["documents"][doc_path]["confidentiality_level"])
            except ValueError:
                return None
        return None

    def remove_document(self, doc_path: str) -> bool:
        """Remove document metadata"""
        try:
            metadata = self._load_metadata()
            if doc_path in metadata["documents"]:
                del metadata["documents"][doc_path]
                self._save_metadata(metadata)
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to remove document metadata: {e}")
            return False

class DocumentManager:
    """
    Enhanced Document Manager with ChromaDB integration for LangChain 1.0 and HuggingFace Embeddings
    
    REFACTOR NOTE: This class is compatible with LangChain 1.0 patterns:
    - Uses langchain-chroma package instead of langchain.vectorstores
    - Retriever supports .invoke() method for Runnable interface
    - Simplified ChromaDB initialization without problematic parameters
    - Uses HuggingFace embeddings instead of Google embeddings
    """
    
    def __init__(self):
        # Note: We now use HuggingFace embeddings instead of Google embeddings
        # since Groq doesn't provide embedding services
        
        self.user_manager = UserManager()
        self.doc_metadata = DocumentMetadataManager()
        
        # Initialize HuggingFace embeddings
        try:
            self.embeddings = HuggingFaceEmbeddings(
                model_name=settings.EMBEDDING_MODEL,
                model_kwargs={'device': 'cpu'},  # Use CPU for better compatibility
                encode_kwargs={'normalize_embeddings': True}
            )
            logger.info("HuggingFace embeddings initialized successfully")
        except Exception as e:
            raise ValueError(f"Failed to initialize embeddings: {str(e)}")
        
        # Initialize ChromaDB with robust error handling
        self.db = self._initialize_chromadb()
        
    def _initialize_chromadb(self):
        """
        Initialize ChromaDB with comprehensive error handling and recovery
        
        REFACTOR NOTE: Uses simplified initialization compatible with langchain-chroma
        """
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                logger.info(f"Initializing ChromaDB (attempt {attempt + 1}/{max_retries})")
                
                # Ensure directory exists
                settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
                
                # FIXED: Simple initialization without problematic client_settings parameter
                db = Chroma(
                    persist_directory=str(settings.CHROMA_DIR),
                    embedding_function=self.embeddings
                )
                
                # Test the database with a simple operation
                try:
                    # Verify ChromaDB is working by attempting to access the client
                    collections = db._client.list_collections()
                    logger.info(f"ChromaDB initialized successfully with {len(collections)} existing collections")
                    return db
                    
                except Exception as test_error:
                    logger.warning(f"ChromaDB test operation failed: {test_error}")
                    if attempt < max_retries - 1:
                        # Try to recover by resetting the database
                        self._reset_chromadb_directory()
                        continue
                    else:
                        raise test_error
                    
            except Exception as e:
                logger.warning(f"ChromaDB initialization attempt {attempt + 1} failed: {e}")
                
                if attempt < max_retries - 1:
                    # Try to reset the directory on subsequent attempts
                    self._reset_chromadb_directory()
                else:
                    # Final attempt failed
                    raise ValueError(f"Failed to initialize ChromaDB after {max_retries} attempts: {str(e)}")
        
        raise ValueError("ChromaDB initialization failed after all retries")
    
    def _reset_chromadb_directory(self):
        """Reset ChromaDB directory for fresh initialization"""
        try:
            import shutil
            if settings.CHROMA_DIR.exists():
                # Create backup with timestamp
                timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
                backup_dir = settings.CHROMA_DIR.parent / f"chroma_backup_{timestamp}"
                shutil.move(str(settings.CHROMA_DIR), str(backup_dir))
                logger.info(f"Moved problematic ChromaDB to backup: {backup_dir}")
            
            # Recreate fresh directory
            settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
            logger.info("Created fresh ChromaDB directory")
            
        except Exception as e:
            logger.error(f"Failed to reset ChromaDB directory: {e}")
            # Try to continue anyway
            settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)

    def get_retriever(self, k: Optional[int] = None, username: Optional[str] = None):
        """
        Get a retriever with access control and LangChain 1.0 compatibility
        
        REFACTOR NOTE: The retriever interface will change in calling code:
        - Old: retriever.get_relevant_documents(query)
        - New: retriever.invoke(query)
        """
        if k is None:
            k = settings.RETRIEVER_K
        
        search_kwargs = {
            "k": k,
            "score_threshold": 0.3,  # Lower threshold for better recall
            "fetch_k": 30,  # Fetch more documents for better results
        }
        
        if username:
            user_role = self.user_manager.get_user_role(username)
            if user_role:
                # Determine allowed levels based on user role
                allowed_levels = set([ConfidentialityLevel.LOW.value])
                
                if user_role.value in ["AI Team", "Admin"]:
                    allowed_levels.add(ConfidentialityLevel.MEDIUM.value)
                
                if user_role.value == "Admin":
                    allowed_levels.add(ConfidentialityLevel.HIGH.value)
                
                # Create filter for allowed confidentiality levels
                search_kwargs["filter"] = {
                    "confidentiality_level": {"$in": list(allowed_levels)}
                }
        
        try:
            # REFACTOR NOTE: as_retriever() method returns a retriever that supports .invoke()
            # in LangChain 1.0, making it compatible with the new Runnable interface
            return self.db.as_retriever(
                search_type="mmr",  # Maximum Marginal Relevance
                search_kwargs=search_kwargs
            )
        except Exception as e:
            logger.warning(f"MMR retriever failed, falling back to similarity: {e}")
            # Fallback to similarity search if MMR fails
            search_kwargs_fallback = {
                "k": k,
                "filter": search_kwargs.get("filter")
            }
            return self.db.as_retriever(
                search_type="similarity",
                search_kwargs=search_kwargs_fallback
            )
        
    def add_document(self, pdf_path: str, username: str, confidentiality_level: ConfidentialityLevel) -> Tuple[bool, str]:
        """
        Add a document to the system with comprehensive error handling
        
        Enhanced to handle various PDF issues and provide detailed feedback
        """
        try:
            # Check permissions
            user_role = self.user_manager.get_user_role(username)
            if not user_role:
                return False, "User not found"
                
            if not self.user_manager.can_upload_document(user_role, confidentiality_level):
                return False, f"User does not have permission to upload {confidentiality_level.value} confidentiality documents"

            # Validate file exists and is accessible
            pdf_file = Path(pdf_path)
            if not pdf_file.exists():
                return False, f"File not found: {pdf_path}"
            
            if not pdf_file.suffix.lower() == '.pdf':
                return False, "Only PDF files are supported"
            
            # Check file size
            file_size = pdf_file.stat().st_size
            max_size = settings.MAX_CONTENT_LENGTH
            if file_size > max_size:
                size_mb = file_size / (1024 * 1024)
                max_mb = max_size / (1024 * 1024)
                return False, f"File too large: {size_mb:.1f}MB (max: {max_mb:.1f}MB)"

            # ENHANCED: Load PDF with comprehensive error handling
            try:
                logger.info(f"Loading PDF: {pdf_file.name} ({file_size / (1024*1024):.2f}MB)")
                
                # Suppress all PDF-related warnings
                with warnings.catch_warnings():
                    warnings.filterwarnings("ignore")
                    loader = PyPDFLoader(pdf_path)
                    pages = loader.load()
                    
                logger.info(f"Successfully loaded PDF with {len(pages)} pages")
                
            except Exception as e:
                logger.error(f"PDF loading error for {pdf_file.name}: {str(e)}")
                error_msg = str(e).lower()
                if "password" in error_msg or "encrypted" in error_msg:
                    return False, "PDF is password-protected or encrypted. Please provide an unprotected version."
                elif "corrupt" in error_msg or "invalid" in error_msg:
                    return False, "PDF file appears to be corrupted or invalid format."
                else:
                    return False, f"Failed to load PDF: {str(e)}"
            
            if not pages:
                return False, "PDF file appears to be empty or contains no readable text"
            
            # Check if pages have content
            total_content = sum(len(page.page_content.strip()) for page in pages)
            if total_content < 50:  # Minimum content threshold
                return False, "PDF contains insufficient text content (may be image-based or empty)"

            # Split text into chunks with enhanced configuration
            text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.CHUNK_SIZE,
                chunk_overlap=settings.CHUNK_OVERLAP,
                length_function=len,
                separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""]  # Enhanced separators
            )
            
            try:
                texts = text_splitter.split_documents(pages)
            except Exception as e:
                return False, f"Failed to split document into chunks: {str(e)}"
            
            if not texts:
                return False, "Document splitting resulted in no text chunks"
            
            # Filter out very short chunks
            meaningful_texts = [text for text in texts if len(text.page_content.strip()) >= 20]
            if not meaningful_texts:
                return False, "No meaningful text chunks found after processing"
            
            texts = meaningful_texts

            # Add comprehensive metadata to each chunk
            current_time = datetime.datetime.now().isoformat()
            document_id = str(hash(f"{pdf_path}{current_time}"))
            
            for i, text in enumerate(texts):
                text.metadata.update({
                    'source': pdf_path,
                    'document_name': pdf_file.name,
                    'chunk_id': f"{document_id}_{i}",
                    'chunk_index': i,
                    'total_chunks': len(texts),
                    'creationdate': current_time,
                    'moddate': current_time,
                    'confidentiality_level': confidentiality_level.value,
                    'uploaded_by': username,
                    'document_id': document_id,
                    'file_size_bytes': file_size,
                    'searchable': True,
                    'content_length': len(text.page_content),
                    'embedding_model': settings.EMBEDDING_MODEL
                })
            
            # REFACTOR: Store in vector database using langchain-chroma
            # The Chroma.add_documents() method works the same way in langchain-chroma
            try:
                logger.info(f"Adding {len(texts)} text chunks to vector database...")
                self.db.add_documents(texts)
                
                # Test that documents were added successfully
                try:
                    # Quick test to verify documents are retrievable
                    test_retriever = self.get_retriever(k=1, username=username)
                    test_results = test_retriever.invoke("test")
                    logger.info(f"Vector database verification: {len(test_results)} documents accessible")
                except Exception as verify_error:
                    logger.warning(f"Could not verify document storage: {verify_error}")
                
                logger.info(f"Successfully added {len(texts)} text chunks to vector database")
                    
            except Exception as e:
                logger.error(f"Vector database storage failed: {e}")
                return False, f"Failed to store in vector database: {str(e)}"
            
            # Store metadata
            try:
                self.doc_metadata.add_document(pdf_path, confidentiality_level, username)
            except Exception as e:
                logger.error(f"Metadata storage failed: {e}")
                return False, f"Failed to store document metadata: {str(e)}"
            
            success_msg = f"Successfully Uploaded"
            logger.info(success_msg)
            return True, success_msg
            
        except Exception as e:
            logger.error(f"Document processing error for {pdf_path}: {str(e)}")
            return False, f"Error processing document: {str(e)}"
    
    def remove_document(self, pdf_path: str, username: str) -> Tuple[bool, str]:
        """Remove a document from the system"""
        try:
            # Check if user has permission (must be uploader or admin)
            user_role = self.user_manager.get_user_role(username)
            if not user_role:
                return False, "User not found"
            
            # Get document metadata to check ownership
            metadata = self.doc_metadata._load_metadata()
            if pdf_path not in metadata.get("documents", {}):
                return False, "Document not found"
            
            doc_info = metadata["documents"][pdf_path]
            if doc_info.get("uploaded_by") != username and user_role.value != "Admin":
                return False, "Permission denied: can only delete your own documents"
            
            # Remove from vector database (this is tricky with Chroma)
            # For now, we'll mark it as deleted in metadata
            # A full implementation would require document IDs for selective deletion
            
            # Remove metadata
            if self.doc_metadata.remove_document(pdf_path):
                return True, f"Document '{Path(pdf_path).name}' removed successfully"
            else:
                return False, "Failed to remove document metadata"
                
        except Exception as e:
            logger.error(f"Document removal error: {e}")
            return False, f"Error removing document: {str(e)}"
    
    def get_document_count(self) -> int:
        """Get total number of documents in the system"""
        try:
            metadata = self.doc_metadata._load_metadata()
            return len(metadata.get("documents", {}))
        except Exception:
            return 0
    
    def get_user_document_count(self, username: str) -> int:
        """Get number of documents uploaded by a specific user"""
        try:
            metadata = self.doc_metadata._load_metadata()
            count = 0
            for doc_info in metadata.get("documents", {}).values():
                if doc_info.get("uploaded_by") == username:
                    count += 1
            return count
        except Exception:
            return 0
    
    def get_user_documents(self, username: str) -> list:
        """Get list of documents uploaded by a specific user"""
        try:
            metadata = self.doc_metadata._load_metadata()
            user_docs = []
            for doc_path, doc_info in metadata.get("documents", {}).items():
                if doc_info.get("uploaded_by") == username:
                    user_docs.append({
                        'path': doc_path,
                        'name': Path(doc_path).name,
                        'confidentiality_level': doc_info.get('confidentiality_level'),
                        'uploaded_at': doc_info.get('uploaded_at'),
                        'last_modified': doc_info.get('last_modified')
                    })
            return sorted(user_docs, key=lambda x: x.get('uploaded_at', ''), reverse=True)
        except Exception as e:
            logger.error(f"Error getting user documents: {e}")
            return []
    
    def get_database_stats(self) -> Dict:
        """Get comprehensive database statistics"""
        try:
            metadata = self.doc_metadata._load_metadata()
            docs = metadata.get("documents", {})
            
            # Count by confidentiality level
            levels = {}
            for doc_info in docs.values():
                level = doc_info.get('confidentiality_level', 'Unknown')
                levels[level] = levels.get(level, 0) + 1
            
            # Count by user
            users = {}
            for doc_info in docs.values():
                user = doc_info.get('uploaded_by', 'Unknown')
                users[user] = users.get(user, 0) + 1
            
            # Try to get vector database stats
            try:
                collections = self.db._client.list_collections()
                vector_count = sum(collection.count() for collection in collections)
            except:
                vector_count = 0
            
            return {
                'total_documents': len(docs),
                'by_confidentiality_level': levels,
                'by_user': users,
                'vector_count': vector_count,
                'chroma_directory': str(settings.CHROMA_DIR),
                'metadata_file': str(self.doc_metadata.db_path),
                'embedding_model': settings.EMBEDDING_MODEL,
                'embedding_type': 'HuggingFace'
            }
        except Exception as e:
            logger.error(f"Error getting database stats: {e}")
            return {'error': str(e)}