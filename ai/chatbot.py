import datetime
import re
import asyncio
import logging
import threading
import time
import gc
from typing import Dict, List, Optional, Tuple, Union, Any
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, RLock

from langchain_groq import ChatGroq                                                                                # type: ignore

from config.settings import settings
from .document_manager import DocumentManager
from .chains.qa_chain import create_qa_chain

# Initialize logger
logger = logging.getLogger(__name__)

class ChatbotService:
    """
    Base chatbot service using Groq LLM with standard synchronous interface
    
    Compatible with LangChain 1.0 patterns using Runnable interface
    """
    
    def __init__(self):
        if not settings.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY not configured")
        
        # Initialize components - DocumentManager now uses langchain-chroma
        self.document_manager = DocumentManager()
        
        # Initialize Groq LLM - compatible with new Runnable patterns
        self.llm = ChatGroq(
            model=settings.LLM_MODEL,
            groq_api_key=settings.GROQ_API_KEY,
            temperature=settings.LLM_TEMPERATURE,
            max_retries=3,
            streaming=False
        )
        
        # Cache for conversation state
        self.conversation_cache = {}
        
        # Thread safety
        self._cache_lock = RLock()
    
    def _is_question_about_documents(self, message: str) -> bool:
        """Determine if the message is asking about document content"""
        document_indicators = [
            r'\b(document|file|pdf|upload|text|content|information)\b',
            r'\b(what.*about|tell me about|explain|describe|summarize)\b',
            r'\b(find|search|look for|show me)\b',
            r'\b(according to|based on|from the)\b',
            r'\?(.*|\s*$)',  # Questions ending with ?
            r'\b(how|what|when|where|who|why|which)\b'
        ]
        
        message_lower = message.lower().strip()
        
        # If it contains question words and isn't just a greeting
        for pattern in document_indicators:
            if re.search(pattern, message_lower, re.IGNORECASE):
                return True
        
        # Check if it's clearly asking for information
        if any(word in message_lower for word in ['what', 'how', 'explain', 'tell', 'describe', 'find', 'show']):
            return True
            
        return False
    
    def _get_document_stats(self, username: str) -> Dict[str, Any]:
        """Get statistics about available documents for the user"""
        try:
            retriever = self.document_manager.get_retriever(username=username)
            
            try:
                test_docs = retriever.invoke("test")
            except Exception as e:
                logger.warning(f"Retriever invoke failed: {e}")
                test_docs = []
            
            return {
                'has_documents': len(test_docs) > 0,
                'document_count': len(test_docs) if len(test_docs) > 0 else 0
            }
        except Exception as e:
            logger.warning(f"Document stats retrieval failed: {e}")
            return {'has_documents': False, 'document_count': 0}
    
    def _enhance_greeting_with_context(self, greeting: str, username: str) -> str:
        """Enhance greeting responses with user context"""
        doc_stats = self._get_document_stats(username)
        
        if doc_stats['has_documents']:
            document_info = ""
        else:
            document_info = " It looks like no documents have been uploaded yet, but once they are, I'll be ready to help you find information from them."
        
        enhanced_greeting = f"{greeting}{document_info}"
        return enhanced_greeting
    
    def process_message(self, message: str, chat_history: List[Tuple[str, str]], username: str) -> Tuple[str, List]:
        """Process a user message and return bot response"""
        try:
            # Validate inputs
            if not isinstance(message, str) or not message.strip():
                return "Please provide a valid message.", []
            
            if not isinstance(username, str) or not username.strip():
                return "Invalid user session.", []
            
            # Get retriever with user access control
            retriever = self.document_manager.get_retriever(username=username)
            
            # Create QA chain using updated factory function
            qa_chain = create_qa_chain(self.llm, retriever)
            
            # Process the message using the QA chain
            result = qa_chain({
                "question": message.strip(),
                "chat_history": chat_history or []
            })
            
            answer = result['answer'].strip()
            query_type = result.get('query_type')
            source_documents = result.get('source_documents', [])
            
            # If it's a greeting, enhance it with document context
            if query_type == "greeting":
                answer = self._enhance_greeting_with_context(answer, username)
            elif query_type == "help":
                # Add information about available documents to help responses
                doc_stats = self._get_document_stats(username)
                if doc_stats['has_documents']:
                    answer += f" Currently, I have access to information from documents in our system."
                else:
                    answer += " Once documents are uploaded to the system, I'll be able to search through them and provide detailed answers to your questions."
            
            # Handle cases where no documents are found but user is asking questions
            elif not query_type and not source_documents:
                if self._is_question_about_documents(message):
                    doc_stats = self._get_document_stats(username)
                    if not doc_stats['has_documents']:
                        answer = f"I don't have any documents to search through yet for '{message}'. Once documents are uploaded to the system, I'll be able to help you find information about this topic."
                    else:
                        answer = f"I couldn't find relevant information for '{message}' in the available documents. The documents might not cover this topic, or you could try rephrasing your question."
            
            return answer, source_documents
            
        except Exception as e:
            logger.error(f"QA chain processing failed: {e}")
            doc_stats = self._get_document_stats(username)
            if not doc_stats['has_documents']:
                return "I'm ready to help you find information from documents, but it looks like no documents have been uploaded to the system yet.", []
            else:
                return f'I encountered an issue while processing your request. Please try rephrasing your question or ask about a different topic.', []
    
    def upload_document(self, pdf_path: str, username: str, confidentiality_level) -> Tuple[bool, str]:
        """Upload a document through the document manager"""
        return self.document_manager.add_document(pdf_path, username, confidentiality_level)
    
    def get_conversation_suggestions(self, username: str) -> List[str]:
        """Get conversation starter suggestions based on available documents"""
        doc_stats = self._get_document_stats(username)
        
        if doc_stats['has_documents']:
            return [
                "What topics are covered in the uploaded documents?",
                "Can you summarize the main points from the documents?",
                "Tell me about the key information available",
                "What can I learn from these documents?",
                "Help me find specific information"
            ]
        else:
            return [
                "Upload a document to get started",
                "What can you help me with?",
                "How do you work?",
                "What types of questions can I ask?"
            ]


class MultilingualChatbotService(ChatbotService):
    """
    Session-aware multilingual chatbot service using NLLB200 with Groq LLM
    
    Enhanced with session language tracking and proper preferred language support.
    """
    
    def __init__(self):
        super().__init__()
        
        # Translation service components with thread safety
        self.translation_service = None
        self.language_registry = None
        self.LanguageCode = None
        self.TranslationRequest = None
        self.translation_available = False
        self.translation_initialized = False
        self.model_available = False  # NLLB200 only
        
        # Thread safety for translation operations
        self._translation_lock = RLock()
        self._initialization_lock = Lock()
        self._async_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="translation")
        
        # Translation cache with size limit
        self._translation_cache = {}
        self._cache_max_size = getattr(settings, 'TRANSLATION_CACHE_SIZE', 1000)
        
        # Session language tracking
        self._session_languages = {}
        self._language_detection_cache = {}
        
        # Initialize translation components
        self._initialize_translation_components()
    
    def __del__(self):
        """Cleanup resources"""
        try:
            if hasattr(self, '_async_executor'):
                self._async_executor.shutdown(wait=False)
        except Exception:
            pass
    
    def _initialize_translation_components(self):
        """Initialize translation components with comprehensive error handling"""
        with self._initialization_lock:
            try:
                from .translation_service import (
                    translation_service, 
                    LanguageCode, 
                    LanguageRegistry, 
                    TranslationRequest
                )
                
                self.translation_service = translation_service
                self.language_registry = LanguageRegistry()
                self.LanguageCode = LanguageCode
                self.TranslationRequest = TranslationRequest
                self.translation_available = True
                
                # Check NLLB200 availability
                self._update_model_availability()
                
                logger.info(f"Translation components initialized - NLLB200: {self.model_available}")
                
            except ImportError as e:
                logger.warning(f"Translation service not available: {e}")
                self.translation_available = False
            except Exception as e:
                logger.error(f"Failed to initialize translation components: {e}")
                self.translation_available = False
    
    def _update_model_availability(self):
        """Update NLLB200 model availability status"""
        try:
            if self.translation_service:
                # Check NLLB200
                if hasattr(self.translation_service, 'nllb200'):
                    self.model_available = self.translation_service.nllb200.is_ready()
                else:
                    self.model_available = self.translation_service.is_ready()
        except Exception as e:
            logger.warning(f"Error checking model availability: {e}")
    
    def _detect_input_language_enhanced(self, text: str) -> str:
        """Enhanced language detection with caching"""
        # Check cache first
        cache_key = hash(text[:100])  # Use first 100 chars for cache key
        if cache_key in self._language_detection_cache:
            return self._language_detection_cache[cache_key]
        
        detected_lang = self._detect_language_safely(text)
        
        # Cache the result
        if len(self._language_detection_cache) > 1000:  # Limit cache size
            # Clear oldest entries
            oldest_keys = list(self._language_detection_cache.keys())[:500]
            for key in oldest_keys:
                self._language_detection_cache.pop(key, None)
        
        self._language_detection_cache[cache_key] = detected_lang
        return detected_lang
    
    def _safe_string_to_language_code(self, lang_code: str):
        """Safely convert string to LanguageCode enum with validation"""
        if not self.translation_available or not self.LanguageCode:
            return None
            
        try:
            if isinstance(lang_code, str):
                # Validate the language code exists
                for code in self.LanguageCode:
                    if code.value == lang_code:
                        return code
                # If not found, try to create it directly
                return self.LanguageCode(lang_code)
            else:
                return lang_code  # Already a LanguageCode
        except (ValueError, AttributeError) as e:
            logger.warning(f"Invalid language code '{lang_code}': {e}")
            try:
                return self.LanguageCode.ENGLISH  # Fallback to English
            except:
                return None
    
    def _run_async_safely(self, coro, timeout: int = 30):
        """Run async function from sync context with robust error handling"""
        try:
            # Try to get existing loop
            try:
                loop = asyncio.get_running_loop()
                # We're in an async context, run in thread
                def run_in_thread():
                    new_loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(new_loop)
                    try:
                        return new_loop.run_until_complete(coro)
                    finally:
                        new_loop.close()
                
                future = self._async_executor.submit(run_in_thread)
                return future.result(timeout=timeout)
                    
            except RuntimeError:
                # No running loop, create one
                try:
                    return asyncio.run(coro)
                except Exception as e:
                    logger.error(f"Failed to run async operation: {e}")
                    raise
        except Exception as e:
            logger.error(f"Async operation failed: {e}")
            raise
    
    def _ensure_translation_initialized(self) -> bool:
        """Ensure translation service is initialized with comprehensive error handling"""
        if not self.translation_available or not self.translation_service:
            logger.debug("Translation service not available")
            return False
            
        if self.translation_initialized:
            return True
            
        with self._initialization_lock:
            if self.translation_initialized:  # Double-check after acquiring lock
                return True
                
            try:
                async def init_translation():
                    if self.translation_service:
                        if hasattr(self.translation_service, 'initialize'):
                            await self.translation_service.initialize()
                        return True
                    return False
                
                success = self._run_async_safely(init_translation(), timeout=60)
                if success:
                    self.translation_initialized = True
                    self._update_model_availability()
                    logger.info("Translation service initialized successfully")
                    return True
                else:
                    logger.error("Translation service initialization returned False")
                    return False
                    
            except Exception as e:
                logger.error(f"Translation service initialization failed: {e}")
                return False
    
    def _get_cache_key(self, text: str, source_lang: str, target_lang: str) -> str:
        """Generate cache key for translation"""
        import hashlib
        key_string = f"{text}:{source_lang}:{target_lang}"
        return hashlib.md5(key_string.encode()).hexdigest()
    
    def _manage_cache_size(self):
        """Manage translation cache size"""
        if len(self._translation_cache) > self._cache_max_size:
            # Remove oldest entries (simple FIFO)
            items_to_remove = len(self._translation_cache) - self._cache_max_size + 100
            keys_to_remove = list(self._translation_cache.keys())[:items_to_remove]
            for key in keys_to_remove:
                self._translation_cache.pop(key, None)
    
    def _translate_text_safely(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translate text using NLLB200 with comprehensive error handling and caching"""
        # Input validation
        if not isinstance(text, str) or not text.strip():
            return text
        
        if not isinstance(source_lang, str) or not isinstance(target_lang, str):
            logger.warning("Invalid language codes provided")
            return text
        
        # Early return if translation not available
        if not self.translation_available or not self.translation_service or not self.TranslationRequest:
            logger.debug("Translation not available, returning original text")
            return text
        
        # Skip translation if same language
        if source_lang == target_lang:
            return text
        
        # Check cache first
        cache_key = self._get_cache_key(text, source_lang, target_lang)
        with self._translation_lock:
            if cache_key in self._translation_cache:
                logger.debug("Translation cache hit")
                return self._translation_cache[cache_key]
        
        # Ensure translation service is initialized
        if not self._ensure_translation_initialized():
            logger.debug("Translation service initialization failed, returning original text")
            return text
        
        try:
            # Convert string language codes to LanguageCode enums with validation
            source_enum = self._safe_string_to_language_code(source_lang)
            target_enum = self._safe_string_to_language_code(target_lang)
            
            if not source_enum or not target_enum:
                logger.warning(f"Invalid language codes: {source_lang} -> {target_lang}, returning original text")
                return text
            
            # Create translation request with proper error handling
            try:
                translation_request = self.TranslationRequest(
                    text=text,
                    source_lang=source_enum,
                    target_lang=target_enum
                )
            except Exception as e:
                logger.error(f"Failed to create translation request: {e}")
                return text
            
            # Perform async translation synchronously with extended timeout
            async def do_translation():
                if self.translation_service:
                    return await self.translation_service.translate(translation_request)
                raise RuntimeError("Translation service is None")
            
            translation_response = self._run_async_safely(do_translation(), timeout=45)
            
            if translation_response and hasattr(translation_response, 'translated_text'):
                translated_text = translation_response.translated_text
                if isinstance(translated_text, str) and translated_text.strip():
                    # Cache the result
                    with self._translation_lock:
                        self._translation_cache[cache_key] = translated_text
                        self._manage_cache_size()
                    
                    # Log which model was used
                    model_used = getattr(translation_response, 'model_used', 'NLLB200')
                    logger.info(f"Successfully translated from {source_lang} to {target_lang} using {model_used}")
                    return translated_text
                else:
                    logger.warning("Translation response was empty or invalid")
                    return text
            else:
                logger.warning("Translation response was invalid")
                return text
                
        except asyncio.TimeoutError:
            logger.error(f"Translation timeout for {source_lang} -> {target_lang}")
            return text
        except Exception as e:
            logger.error(f"Translation failed: {e}")
            return text
    
    def _detect_language_safely(self, message: str) -> str:
        """Detect language with improved error handling and fallbacks"""
        if not self.translation_available or not self.translation_service:
            logger.debug("Translation service not available for language detection")
            return self._detect_language_fallback(message)
            
        if not self._ensure_translation_initialized():
            logger.debug("Translation service not initialized for language detection")
            return self._detect_language_fallback(message)
        
        # Input validation
        if not isinstance(message, str) or not message.strip():
            return "en"
            
        try:
            detected = self.translation_service.detect_language(message)
            if detected and hasattr(detected, 'value'):
                detected_lang = detected.value
                logger.info(f"Language detected: {detected_lang}")
                return detected_lang
            else:
                logger.debug("Language detection returned invalid result, using fallback")
                return self._detect_language_fallback(message)
        except Exception as e:
            logger.error(f"Language detection failed: {e}, using fallback")
            return self._detect_language_fallback(message)
    
    def _detect_language_fallback(self, message: str) -> str:
        """Fallback language detection using character patterns"""
        import re
        
        # Enhanced pattern-based detection
        if re.search(r'[\u0900-\u097F]', message):  # Devanagari script
            if re.search(r'[ण ड़ ढ़ ण]', message):  # Marathi-specific characters
                return 'mr'
            else:
                return 'hi'  # Default Devanagari to Hindi
        elif re.search(r'[\u0980-\u09FF]', message):  # Bengali script
            if re.search(r'[ৰ ৱ]', message):  # Assamese-specific
                return 'as'
            else:
                return 'bn'
        elif re.search(r'[\u0B80-\u0BFF]', message):  # Tamil
            return 'ta'
        elif re.search(r'[\u0C00-\u0C7F]', message):  # Telugu
            return 'te'
        elif re.search(r'[\u0C80-\u0CFF]', message):  # Kannada
            return 'kn'
        elif re.search(r'[\u0D00-\u0D7F]', message):  # Malayalam
            return 'ml'
        elif re.search(r'[\u0A80-\u0AFF]', message):  # Gujarati
            return 'gu'
        elif re.search(r'[\u0A00-\u0A7F]', message):  # Punjabi
            return 'pa'
        elif re.search(r'[\u0B00-\u0B7F]', message):  # Oriya
            return 'or'
        elif re.search(r'[\u0600-\u06FF\u0750-\u077F]', message):  # Arabic/Urdu
            return 'ur'
        # Global languages
        elif re.search(r'[¿¡ñáéíóúü]', message):
            return 'es'
        elif re.search(r'[àâäéèêëïîôöùûüÿç]', message):
            return 'fr'
        elif re.search(r'[äöüßÄÖÜ]', message):
            return 'de'
        elif re.search(r'[\u4e00-\u9fff]', message):
            return 'zh'
        else:
            return 'en'  # Default to English
    
    def _get_language_info_safely(self, lang_code: str) -> Optional[Dict[str, Any]]:
        """Get language info with comprehensive null safety"""
        if not self.translation_available or not self.language_registry or not self.LanguageCode:
            return None
            
        try:
            lang_enum = self._safe_string_to_language_code(lang_code)
            if not lang_enum:
                return None
                
            lang_info = self.language_registry.get_language_info(lang_enum)
            if lang_info:
                return {
                    "name": lang_info.name,
                    "native_name": lang_info.native_name,
                    "is_indian": lang_info.is_indian,
                    "is_global": getattr(lang_info, 'is_global', False),
                    "script": lang_info.script
                }
        except Exception as e:
            logger.error(f"Failed to get language info for {lang_code}: {e}")
            
        return None
    
    def _enhance_greeting_with_context(self, greeting: str, username: str, response_lang: str = "en") -> str:
        """Enhanced greeting with language info and comprehensive null safety"""
        doc_stats = self._get_document_stats(username)
        
        base_greeting = greeting
        
        if doc_stats['has_documents']:
            document_info = " I can help you explore the uploaded documents in your preferred language."
        else:
            document_info = " Once documents are uploaded, I'll be ready to help you find information from them in your preferred language."
        
        # Add language-specific greeting enhancement
        if response_lang != "en" and self.translation_available:
            lang_info = self._get_language_info_safely(response_lang)
            if lang_info:
                document_info += f" I can communicate with you in {lang_info['native_name']} ({lang_info['name']})."
        
        # Add model information for transparency
        # model_info = self._get_model_info_string()
        # if model_info:
        #     document_info += f" {model_info}"
        
        return base_greeting + document_info
    
    # def _get_model_info_string(self) -> str:
    #     """Get user-friendly model information string"""
    #     try:
    #         if self.model_available:
    #             return "I use NLLB-200 for multilingual translation support with Groq for AI responses."
    #         else:
    #             return "Translation services are currently limited to English, but I use Groq for fast AI responses."
    #     except Exception:
    #         return ""
    
    def process_message(self, message: str, chat_history: List[Tuple[str, str]], username: str) -> Tuple[str, List]:
        """Process message with basic multilingual support (backward compatibility)"""
        return self.process_message_with_language(message, chat_history, username, "en", True)
    
    def process_message_with_language(self, 
                                    message: str, 
                                    chat_history: List[Tuple[str, str]], 
                                    username: str,
                                    preferred_language: str = "en",
                                    auto_detect_language: bool = True,
                                    session_language: Optional[str] = None) -> Tuple[str, List]:
        """
        Process message with session-aware language handling using Groq LLM
        
        FIXED LOGIC:
        1. If preferred_language is explicitly specified (including 'en'), ALWAYS use it
        2. Only fall back to detected input language if no preference is given
        3. Track session language changes automatically
        """
        # Input validation
        if not isinstance(message, str) or not message.strip():
            return "Please provide a valid message.", []
        
        if not isinstance(username, str) or not username.strip():
            return "Invalid user session.", []
        
        if not isinstance(preferred_language, str):
            logger.warning("Invalid preferred_language type, using detected input language")
            preferred_language = None
        
        try:
            start_time = datetime.datetime.now()
            
            # STEP 1: Detect input language if auto-detection is enabled
            detected_input_language = None
            if auto_detect_language:
                detected_input_language = self._detect_input_language_enhanced(message)
                logger.info(f"Detected input language: {detected_input_language}")
            
            # STEP 2: FIXED LOGIC - Determine response language based on preference
            # KEY FIX: Check if preferred_language is explicitly set (including 'en') FIRST
            if preferred_language and preferred_language.strip():
                # User has explicitly specified a preferred language (including 'en') - ALWAYS use it
                response_language = preferred_language.strip().lower()
                logger.info(f"Using user-specified preferred language: {response_language}")
            elif detected_input_language and detected_input_language != "en":
                # No explicit preference, but input is non-English - respond in same language
                response_language = detected_input_language
                logger.info(f"No preference specified, using detected input language as response language: {response_language}")
            else:
                # Default to English
                response_language = "en"
                logger.info("Using English as response language (default)")
            
            # Track session language evolution
            if session_language and session_language != response_language:
                logger.info(f"Session language change detected: {session_language} -> {response_language}")
            
            # STEP 3: Translate input to English if needed for AI processing
            english_message = message
            translation_metadata = {
                'input_translated': False,
                'input_model_used': None,
                'input_fallback_used': False
            }
            
            if detected_input_language and detected_input_language != "en" and self.translation_available:
                try:
                    translated_input = self._translate_text_safely(message, detected_input_language, "en")
                    if translated_input != message and len(translated_input.strip()) > 0:
                        english_message = translated_input
                        translation_metadata['input_translated'] = True
                        translation_metadata['input_model_used'] = "NLLB200"
                        logger.info(f"Translated input to English using NLLB200")
                    else:
                        logger.debug("Translation didn't produce different result, using original")
                except Exception as e:
                    logger.warning(f"Input translation failed, using original: {e}")
                    translation_metadata['input_fallback_used'] = True
            
            # STEP 4: Process through base AI system (in English) using Groq
            try:
                retriever = self.document_manager.get_retriever(username=username)
                qa_chain = create_qa_chain(self.llm, retriever)
                
                # Process the message using the updated QA chain
                result = qa_chain({
                    "question": english_message,
                    "chat_history": chat_history or []
                })
                
                english_answer = result['answer'].strip()
                query_type = result.get('query_type')
                source_documents = result.get('source_documents', [])
                
            except Exception as e:
                logger.error(f"AI processing failed: {e}")
                # Fallback to base class implementation
                try:
                    return super().process_message(message, chat_history, username)
                except Exception as fallback_error:
                    logger.error(f"Fallback also failed: {fallback_error}")
                    return "I encountered an issue processing your request. Please try again.", []
            
            # STEP 5: Enhance response based on type and context (in English first)
            if query_type == "greeting":
                english_answer = self._enhance_greeting_with_context(
                    english_answer, username, response_language
                )
            elif query_type == "help":
                # Add multilingual help information
                doc_stats = self._get_document_stats(username)
                # model_info = self._get_model_info_string()
                
                if doc_stats['has_documents']:
                    english_answer += f" I have access to information from documents in our system."
                else:
                    english_answer += f" Once documents are uploaded, I'll be able to search through them."
            
            # Handle cases where no documents are found
            elif not query_type and not source_documents:
                if self._is_question_about_documents(english_message):
                    doc_stats = self._get_document_stats(username)
                    if not doc_stats['has_documents']:
                        english_answer = f"I don't have any documents to search through yet for your question. Once documents are uploaded to the system, I'll be able to help you find information about this topic."
                    else:
                        english_answer = f"I couldn't find relevant information for your question in the available documents. The documents might not cover this topic, or you could try rephrasing your question."
            
            # STEP 6: Translate response to target language (if different from English)
            final_answer = english_answer
            response_metadata = {
                'response_translated': False,
                'response_model_used': None,
                'response_fallback_used': False
            }
            
            if response_language != "en" and self.translation_available:
                try:
                    translated_answer = self._translate_text_safely(english_answer, "en", response_language)
                    if translated_answer != english_answer and len(translated_answer.strip()) > 0:
                        final_answer = translated_answer
                        response_metadata['response_translated'] = True
                        response_metadata['response_model_used'] = "NLLB200"
                        logger.info(f"Translated response to {response_language} using NLLB200")
                    else:
                        logger.debug("Response translation didn't produce different result or failed, using English")
                        if response_language != "en":
                            # Add a note in the detected language if possible
                            note_translations = {
                                'hi': '(नोट: अनुवाद में समस्या के कारण अंग्रेजी में दिखाया गया)',
                                'bn': '(নোট: অনুবাদ সমস্যার কারণে ইংরেজিতে দেখানো হয়েছে)',
                                'ta': '(குறிப்பு: மொழிபெயர்ப்பு சிக்கல் காரணமாக ஆங்கிலத்தில் காட்டப்பட்டுள்ளது)',
                                'es': '(Nota: Se muestra en inglés debido a problemas de traducción)',
                                'fr': '(Note: Affiché en anglais en raison de problèmes de traduction)',
                            }
                            note = note_translations.get(response_language, f"(Note: Response could not be translated to {response_language})")
                            final_answer = english_answer + f"\n\n{note}"
                except Exception as e:
                    logger.warning(f"Response translation failed: {e}")
                    response_metadata['response_fallback_used'] = True
                    if response_language != "en":
                        note_translations = {
                            'hi': '(नोट: अनुवाद विफल, अंग्रेजी में दिखाया गया)',
                            'bn': '(নোট: অনুবাদ ব্যর্থ, ইংরেজিতে দেখানো)',
                            'ta': '(குறிப்பு: மொழிபெயர்ப்பு தோல்வி, ஆங்கிலத்தில் காட்டப்பட்டுள்ளது)',
                            'es': '(Nota: Traducción falló, mostrado en inglés)',
                            'fr': '(Note: Traduction échouée, affiché en anglais)',
                        }
                        note = note_translations.get(response_language, f"(Note: Translation to {response_language} failed, showing in English)")
                        final_answer = english_answer + f"\n\n{note}"
            
            # Calculate processing time
            processing_time = (datetime.datetime.now() - start_time).total_seconds()
            logger.info(f"Message processed in {processing_time:.2f}s - Input: {detected_input_language or 'N/A'}, Response: {response_language}")
            
            return final_answer, source_documents
            
        except Exception as e:
            logger.error(f"Enhanced multilingual processing completely failed: {e}")
            # Last resort fallback to base class implementation
            try:
                return super().process_message(message, chat_history, username)
            except Exception as ultimate_fallback_error:
                logger.error(f"Ultimate fallback also failed: {ultimate_fallback_error}")
                return "I apologize, but I encountered a technical issue. Please try your request again.", []
    
    def upload_document(self, pdf_path: str, username: str, confidentiality_level) -> Tuple[bool, str]:
        """Upload a document through the document manager (same signature as parent)"""
        return self.document_manager.add_document(pdf_path, username, confidentiality_level)
    
    def get_conversation_suggestions(self, username: str, user_language: str = "en") -> List[str]:
        """Get conversation starter suggestions in user's language with comprehensive error handling"""
        doc_stats = self._get_document_stats(username)
        
        if doc_stats['has_documents']:
            suggestions_english = [
                "What topics are covered in the uploaded documents?",
                "Can you summarize the main points from the documents?",
                "Tell me about the key information available",
                "What can I learn from these documents?",
                "Help me find specific information"
            ]
        else:
            suggestions_english = [
                "Upload a document to get started",
                "What can you help me with?",
                "How do you work with different languages?",
                "What types of questions can I ask?",
                "Tell me about your multilingual capabilities"
            ]
        
        # Return English if translation not available or same language
        if user_language == "en" or not self.translation_available:
            return suggestions_english
        
        try:
            if not self._ensure_translation_initialized():
                return suggestions_english
                
            translated_suggestions = []
            for suggestion in suggestions_english:
                translated = self._translate_text_safely(suggestion, "en", user_language)
                # Only add if translation was successful and different
                if translated != suggestion and len(translated.strip()) > 0:
                    translated_suggestions.append(translated)
                else:
                    translated_suggestions.append(suggestion)  # Fallback to English
            
            return translated_suggestions
            
        except Exception as e:
            logger.error(f"Failed to translate suggestions: {e}")
            return suggestions_english
    
    def get_supported_languages(self) -> Dict[str, Any]:
        """Get supported languages information using NLLB200"""
        if not self.translation_available or not self.translation_service:
            return {
                "error": "Translation service not available",
                "fallback_languages": [{"code": "en", "name": "English"}],
                "service_status": "unavailable",
                "message": "Only English is available"
            }
            
        try:
            if not self._ensure_translation_initialized():
                return {
                    "error": "Translation service initialization failed",
                    "fallback_languages": [{"code": "en", "name": "English"}],
                    "service_status": "failed_initialization",
                    "message": "Translation service could not be initialized"
                }
            
            # Get supported languages synchronously
            async def get_languages():
                if self.translation_service:
                    languages_info = self.translation_service.get_supported_languages()
                    
                    # Add NLLB200 information
                    languages_info['model_info'] = {
                        'primary_model': 'NLLB-200',
                        'fallback_model': None,
                        'model_available': self.model_available,
                        'recommendation': self._get_model_recommendation(),
                        'ai_model': 'Groq LLaMA-3.3-70B'
                    }
                    
                    # Add behavior information
                    languages_info['language_behavior'] = {
                        'preferred_language_support': 'User can specify preferred_language for responses',
                        'input_detection': 'Automatic per-message detection when enabled',
                        'response_strategy': 'ALWAYS responds in preferred_language if specified (including English)',
                        'session_tracking': 'Automatic session language adaptation',
                        'language_switching': 'Seamless within conversation',
                        'ai_processing': 'Groq LLaMA for fast responses'
                    }
                    
                    return languages_info
                return {"error": "Translation service is None"}
            
            result = self._run_async_safely(get_languages(), timeout=30)
            
            # Ensure result is a dictionary and add service status
            if isinstance(result, dict) and "error" not in result:
                result["service_status"] = "available"
                result["message"] = f"Multilingual support is active using NLLB-200 with Groq LLaMA for AI processing. Preferred language always respected."
                return result
            else:
                return {
                    "error": result.get("error", "Invalid response from translation service"),
                    "fallback_languages": [{"code": "en", "name": "English"}],
                    "service_status": "invalid_response",
                    "message": "Translation service responded with errors"
                }
                
        except Exception as e:
            logger.error(f"Failed to get supported languages: {e}")
            return {
                "error": str(e),
                "fallback_languages": [{"code": "en", "name": "English"}],
                "service_status": "error",
                "message": "Failed to retrieve language information"
            }
    
    def _get_model_recommendation(self) -> str:
        """Get model recommendation for NLLB200 with Groq"""
        if self.model_available:
            return "NLLB-200 available with Groq LLaMA - provides fast AI responses with preferred language support that ALWAYS respects user preference"
        else:
            return "Groq LLaMA available for fast AI responses - translation models limited to English"
    
    def translate_text(self, text: str, source_lang: str, target_lang: str) -> Dict[str, Any]:
        """Direct translation method using NLLB200 with comprehensive error handling"""
        if not self.translation_available or not self.translation_service:
            return {
                "error": "Translation service not available",
                "original_text": text,
                "translated_text": text,  # Return original as fallback
                "success": False,
                "service_status": "unavailable",
                "message": "Translation service is not available"
            }
        
        # Input validation
        if not isinstance(text, str) or not text.strip():
            return {
                "error": "Invalid or empty text",
                "original_text": text,
                "translated_text": text,
                "success": False,
                "service_status": "invalid_input",
                "message": "Text must be a non-empty string"
            }
        
        # Handle auto-detection
        if source_lang == "auto":
            source_lang = self._detect_input_language_enhanced(text)
            logger.info(f"Auto-detected source language: {source_lang}")
        
        if not isinstance(source_lang, str) or not isinstance(target_lang, str):
            return {
                "error": "Invalid language codes",
                "original_text": text,
                "translated_text": text,
                "success": False,
                "service_status": "invalid_input",
                "message": "Language codes must be strings"
            }
        
        try:
            start_time = datetime.datetime.now()
            translated_text = self._translate_text_safely(text, source_lang, target_lang)
            processing_time = (datetime.datetime.now() - start_time).total_seconds()
            
            # Check if translation was successful
            success = (translated_text != text) or (source_lang == target_lang)
            
            return {
                "original_text": text,
                "translated_text": translated_text,
                "source_language": source_lang,
                "target_language": target_lang,
                "auto_detected_source": source_lang != target_lang,
                "processing_time": processing_time,
                "success": success,
                "service_status": "available",
                "model_used": "NLLB200",
                "ai_model": "Groq LLaMA-3.3-70B",
                "message": "Translation completed" if success else "Translation returned original text"
            }
        except Exception as e:
            logger.error(f"Direct translation failed: {e}")
            return {
                "error": str(e),
                "original_text": text,
                "translated_text": text,  # Return original as fallback
                "success": False,
                "service_status": "error",
                "message": "Translation failed with error"
            }
    
    def detect_language(self, text: str) -> Dict[str, Any]:
        """Detect language of text with comprehensive error handling"""
        if not self.translation_available or not self.translation_service:
            return {
                "detected_language": self._detect_language_fallback(text),
                "confidence": "medium",
                "service_available": False,
                "error": "Translation service not available",
                "message": "Using fallback language detection",
                "detection_method": "pattern_based"
            }
        
        # Input validation
        if not isinstance(text, str) or not text.strip():
            return {
                "detected_language": "en",
                "confidence": "low",
                "service_available": True,
                "error": "Invalid or empty text",
                "message": "Text must be a non-empty string"
            }
        
        try:
            # Use enhanced detection with caching
            detected = self._detect_input_language_enhanced(text)
            
            # Get language info if available
            lang_info = self._get_language_info_safely(detected) if detected else {}
            
            return {
                "detected_language": detected,
                "confidence": "high" if self.translation_initialized else "medium",
                "language_info": lang_info or {},
                "service_available": True,
                "detection_method": "enhanced" if self.translation_initialized else "pattern_based",
                "text_sample": text[:100] + ("..." if len(text) > 100 else ""),
                "message": f"Detected language: {detected}",
                "behavior_note": "This detection is used for automatic response language matching with Groq AI when preferred_language is not specified"
            }
        except Exception as e:
            logger.error(f"Language detection failed: {e}")
            fallback_lang = self._detect_language_fallback(text)
            return {
                "detected_language": fallback_lang,
                "confidence": "low",
                "error": str(e),
                "service_available": False,
                "detection_method": "fallback",
                "message": f"Detection failed, using fallback: {fallback_lang}"
            }
    
    def get_translation_service_status(self) -> Dict[str, Any]:
        """Get detailed translation service status for NLLB200 with Groq integration"""
        if not self.translation_available:
            return {
                "available": False,
                "error": "Translation service not initialized",
                "models": {},
                "primary_model": None,
                "ai_model": "Groq LLaMA-3.3-70B"
            }
        
        try:
            # Update model availability
            self._update_model_availability()
            
            status = {
                "available": True,
                "primary_model": {
                    "name": "NLLB-200",
                    "available": self.model_available,
                    "status": "ready" if self.model_available else "not_ready",
                    "priority": "primary"
                },
                "ai_model": {
                    "name": "Groq LLaMA-3.3-70B",
                    "status": "ready",
                    "purpose": "AI conversation processing"
                },
                "overall_status": "ready" if self.model_available else "not_ready",
                "recommendation": self._get_model_recommendation(),
                "cache_size": len(self._translation_cache),
                "cache_max_size": self._cache_max_size,
                "language_behavior": {
                    "preferred_language_support": "Users can specify preferred_language for responses",
                    "input_detection": "Automatic per-message detection when enabled",
                    "response_strategy": "Preferred language ALWAYS takes precedence (including English)", 
                    "session_awareness": "Tracks language evolution within sessions",
                    "language_switching": "Seamless automatic adaptation",
                    "ai_processing": "Fast Groq LLaMA responses"
                },
                "performance": {
                    "detection_cache_size": len(self._language_detection_cache),
                    "translation_cache_hit_ratio": "varies",
                    "session_language_tracking": "enabled",
                    "ai_response_speed": "optimized with Groq",
                    "preferred_language_priority": "high - ALWAYS respected"
                }
            }
            
            # Add detailed model statuses if available
            if self.translation_service and hasattr(self.translation_service, 'get_model_statuses'):
                try:
                    model_statuses = self.translation_service.get_model_statuses()
                    status["detailed_statuses"] = model_statuses
                except Exception as e:
                    logger.warning(f"Could not get detailed model statuses: {e}")
            
            # Add usage statistics if available
            if hasattr(self.translation_service, 'usage_stats'):
                try:
                    usage_stats = getattr(self.translation_service, 'usage_stats', None)
                    if usage_stats is not None:
                        status["usage_statistics"] = usage_stats
                except Exception as e:
                    logger.warning(f"Could not get usage statistics: {e}")
            
            return status
            
        except Exception as e:
            logger.error(f"Error getting translation service status: {e}")
            return {
                "available": False,
                "error": str(e),
                "models": {},
                "primary_model": None,
                "ai_model": "Groq LLaMA-3.3-70B"
            }