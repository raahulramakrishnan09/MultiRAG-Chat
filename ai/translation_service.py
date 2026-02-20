"""
Simplified Translation Service - NLLB200 Only
Removed IndicTrans2 completely, using NLLB200 as the sole translation engine
"""

import logging
import asyncio
import os
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional, Tuple, Any, Callable
from enum import Enum
from dataclasses import dataclass, field
from pathlib import Path
import torch
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM, pipeline
import re
import psutil
import nltk
from nltk.tokenize import sent_tokenize
from config.settings import settings

logger = logging.getLogger(__name__)

class TranslationModel(str, Enum):
    NLLB_200 = "nllb-200"
    GOOGLE_TRANSLATE = "google"

class LanguageCode(str, Enum):
    # English
    ENGLISH = "en"
    
    # Indian Languages
    HINDI = "hi"
    BENGALI = "bn"
    GUJARATI = "gu"
    MARATHI = "mr"
    TAMIL = "ta"
    TELUGU = "te"
    KANNADA = "kn"
    MALAYALAM = "ml"
    PUNJABI = "pa"
    ORIYA = "or"
    ASSAMESE = "as"
    URDU = "ur"
    
    # Global languages
    SPANISH = "es"
    FRENCH = "fr"
    GERMAN = "de"
    CHINESE = "zh"
    ARABIC = "ar"

class ModelLoadingStatus(str, Enum):
    NOT_STARTED = "not_started"
    LOADING = "loading"
    LOADED = "loaded"
    FAILED = "failed"
    DISABLED = "disabled"

@dataclass
class ModelStatus:
    """Track the status of model loading"""
    status: ModelLoadingStatus = ModelLoadingStatus.NOT_STARTED
    loading_start_time: Optional[float] = None
    loading_end_time: Optional[float] = None
    error_message: Optional[str] = None
    memory_usage: Optional[float] = None
    model_size: Optional[str] = None
    
    @property
    def loading_time(self) -> Optional[float]:
        if self.loading_start_time and self.loading_end_time:
            return self.loading_end_time - self.loading_start_time
        return None
    
    @property
    def is_ready(self) -> bool:
        return self.status == ModelLoadingStatus.LOADED

@dataclass
class LanguageInfo:
    code: LanguageCode
    name: str
    native_name: str
    is_indian: bool
    is_global: bool
    script: str
    supported_models: List[TranslationModel]

@dataclass
class TranslationRequest:
    text: str
    source_lang: LanguageCode
    target_lang: LanguageCode
    preferred_model: Optional[TranslationModel] = None
    preserve_formatting: bool = True

@dataclass
class TranslationResponse:
    translated_text: str
    source_lang: LanguageCode
    target_lang: LanguageCode
    model_used: TranslationModel
    confidence_score: float
    processing_time: float

@dataclass
class StartupConfig:
    """Configuration for startup model loading"""
    preload_models: bool = True
    preload_timeout: int = 300
    parallel_loading: bool = False
    max_loading_workers: int = 1
    fail_fast: bool = False
    memory_check: bool = True
    progress_callback: Optional[Callable[[str, float], None]] = None

class LanguageRegistry:
    """Registry of supported languages and their properties"""
    
    LANGUAGES = {
        # English
        LanguageCode.ENGLISH: LanguageInfo(
            LanguageCode.ENGLISH, "English", "English", False, True, "Latin",
            [TranslationModel.NLLB_200]
        ),
        
        # Indian Languages
        LanguageCode.HINDI: LanguageInfo(
            LanguageCode.HINDI, "Hindi", "हिन्दी", True, False, "Devanagari",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.BENGALI: LanguageInfo(
            LanguageCode.BENGALI, "Bengali", "বাংলা", True, False, "Bengali",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.TAMIL: LanguageInfo(
            LanguageCode.TAMIL, "Tamil", "தமிழ்", True, False, "Tamil",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.TELUGU: LanguageInfo(
            LanguageCode.TELUGU, "Telugu", "తెలుగు", True, False, "Telugu",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.MARATHI: LanguageInfo(
            LanguageCode.MARATHI, "Marathi", "मराठी", True, False, "Devanagari",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.GUJARATI: LanguageInfo(
            LanguageCode.GUJARATI, "Gujarati", "ગુજરાતી", True, False, "Gujarati",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.KANNADA: LanguageInfo(
            LanguageCode.KANNADA, "Kannada", "ಕನ್ನಡ", True, False, "Kannada",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.MALAYALAM: LanguageInfo(
            LanguageCode.MALAYALAM, "Malayalam", "മലയാളം", True, False, "Malayalam",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.PUNJABI: LanguageInfo(
            LanguageCode.PUNJABI, "Punjabi", "ਪੰਜਾਬੀ", True, False, "Gurmukhi",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.ORIYA: LanguageInfo(
            LanguageCode.ORIYA, "Oriya", "ଓଡ଼ିଆ", True, False, "Oriya",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.URDU: LanguageInfo(
            LanguageCode.URDU, "Urdu", "اردو", True, False, "Arabic",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.ASSAMESE: LanguageInfo(
            LanguageCode.ASSAMESE, "Assamese", "অসমীয়া", True, False, "Bengali",
            [TranslationModel.NLLB_200]
        ),
        
        # Global Languages
        LanguageCode.SPANISH: LanguageInfo(
            LanguageCode.SPANISH, "Spanish", "Español", False, True, "Latin",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.FRENCH: LanguageInfo(
            LanguageCode.FRENCH, "French", "Français", False, True, "Latin",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.GERMAN: LanguageInfo(
            LanguageCode.GERMAN, "German", "Deutsch", False, True, "Latin",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.CHINESE: LanguageInfo(
            LanguageCode.CHINESE, "Chinese", "中文", False, True, "Chinese",
            [TranslationModel.NLLB_200]
        ),
        LanguageCode.ARABIC: LanguageInfo(
            LanguageCode.ARABIC, "Arabic", "العربية", False, True, "Arabic",
            [TranslationModel.NLLB_200]
        ),
    }
    
    @classmethod
    def get_indian_languages(cls) -> List[LanguageInfo]:
        return [lang for lang in cls.LANGUAGES.values() if lang.is_indian]
    
    @classmethod
    def get_global_languages(cls) -> List[LanguageInfo]:
        return [lang for lang in cls.LANGUAGES.values() if lang.is_global]
    
    @classmethod
    def get_supported_languages(cls, model: TranslationModel) -> List[LanguageInfo]:
        return [lang for lang in cls.LANGUAGES.values() if model in lang.supported_models]
    
    @classmethod
    def get_language_info(cls, code: LanguageCode) -> Optional[LanguageInfo]:
        return cls.LANGUAGES.get(code)

def setup_nltk_safely():
    """Setup NLTK with comprehensive error handling and fallback"""
    nltk_available = False
    sent_tokenize_func = None
    
    try:
        try:
            _create_unverified_https_context = ssl._create_unverified_context
        except AttributeError:
            pass
        else:
            ssl._create_default_https_context = _create_unverified_https_context
        

        
        try:
            sent_tokenize("Test sentence.")
            nltk_available = True
            sent_tokenize_func = sent_tokenize
            logger.info("NLTK punkt tokenizer already available and working")
            
        except (LookupError, OSError, FileNotFoundError) as e:
            logger.warning(f"NLTK punkt tokenizer not found: {e}")
            logger.info("Attempting to download NLTK punkt data...")
            
            try:
                nltk.download('punkt', quiet=True)
                nltk.download('punkt_tab', quiet=True)
                
                sent_tokenize("Test sentence.")
                nltk_available = True
                sent_tokenize_func = sent_tokenize
                logger.info("NLTK punkt tokenizer downloaded and working")
                
            except Exception as download_error:
                logger.error(f"Failed to download NLTK data: {download_error}")
                nltk_available = False
        
    except ImportError:
        logger.warning("NLTK not installed, using fallback sentence tokenizer")
        nltk_available = False
    except Exception as e:
        logger.error(f"NLTK setup failed: {e}")
        nltk_available = False
    
    if not nltk_available:
        def fallback_sent_tokenize(text):
            """Simple fallback sentence tokenizer"""
            sentences = re.split(r'[.!?]+', text)
            sentences = [s.strip() for s in sentences if s.strip()]
            if not sentences:
                return [text]
            return sentences
        
        sent_tokenize_func = fallback_sent_tokenize
        logger.info("Using fallback sentence tokenizer")
    
    return nltk_available, sent_tokenize_func

def get_memory_usage() -> float:
    """Get current memory usage in GB"""
    try:
        process = psutil.Process()
        return process.memory_info().rss / (1024 ** 3)
    except ImportError:
        return 0.0

def check_available_memory() -> float:
    """Check available system memory in GB"""
    try:
        return psutil.virtual_memory().available / (1024 ** 3)
    except ImportError:
        return 8.0

class NLLB200Service:
    """Simplified NLLB-200 translation service as the sole translation engine"""
    
    def __init__(self):
        self.model_name = "facebook/nllb-200-distilled-600M"
        self.pipeline = None
        self.status = ModelStatus()
        self.nltk_available = False
        self.sent_tokenize = None
        
        # NLLB language codes mapping (comprehensive)
        self.lang_code_mapping = {
            # English
            LanguageCode.ENGLISH: "eng_Latn",
            
            # Indian Languages
            LanguageCode.HINDI: "hin_Deva",
            LanguageCode.BENGALI: "ben_Beng",
            LanguageCode.TAMIL: "tam_Taml",
            LanguageCode.TELUGU: "tel_Telu",
            LanguageCode.MARATHI: "mar_Deva",
            LanguageCode.GUJARATI: "guj_Gujr",
            LanguageCode.KANNADA: "kan_Knda",
            LanguageCode.MALAYALAM: "mal_Mlym",
            LanguageCode.PUNJABI: "pan_Guru",
            LanguageCode.ORIYA: "ory_Orya",
            LanguageCode.ASSAMESE: "asm_Beng",
            LanguageCode.URDU: "urd_Arab",
            
            # Global Languages
            LanguageCode.SPANISH: "spa_Latn",
            LanguageCode.FRENCH: "fra_Latn",
            LanguageCode.GERMAN: "deu_Latn",
            LanguageCode.CHINESE: "zho_Hans",
            LanguageCode.ARABIC: "arb_Arab",
        }
    
    def is_ready(self) -> bool:
        return self.status.is_ready
    
    def get_status(self) -> ModelStatus:
        return self.status
    
    async def preload(self, progress_callback: Optional[Callable[[str, float], None]] = None) -> bool:
        """Preload NLLB-200 model"""
        if not getattr(settings, 'ENABLE_NLLB200', True):
            self.status.status = ModelLoadingStatus.DISABLED
            logger.info("NLLB-200 disabled in configuration")
            return True
        
        self.status.status = ModelLoadingStatus.LOADING
        self.status.loading_start_time = time.time()
        
        try:
            logger.info("Preloading NLLB-200 model...")
            
            if progress_callback:
                progress_callback("Setting up NLTK for NLLB-200", 0.1)
            
            self.nltk_available, self.sent_tokenize = setup_nltk_safely()
            
            if progress_callback:
                progress_callback("Loading NLLB-200 pipeline", 0.3)
            
            device = 0 if torch.cuda.is_available() else -1
            self.pipeline = pipeline(
                "translation",
                model=self.model_name,
                dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
                device=device,
                # use_safetensors=False
            )
            
            if progress_callback:
                progress_callback("NLLB-200 model loaded successfully", 1.0)
            
            self.status.status = ModelLoadingStatus.LOADED
            self.status.loading_end_time = time.time()
            self.status.memory_usage = get_memory_usage()
            self.status.model_size = "~1.2GB"
            
            nltk_status = "available" if self.nltk_available else "fallback"
            logger.info(f"NLLB-200 model preloaded successfully in {self.status.loading_time:.2f}s (NLTK: {nltk_status})")
            return True
            
        except Exception as e:
            self.status.status = ModelLoadingStatus.FAILED
            self.status.error_message = str(e)
            self.status.loading_end_time = time.time()
            logger.error(f"NLLB-200 preload failed: {str(e)}")
            return False
    
    async def initialize(self):
        """Initialize method for backward compatibility"""
        if not self.is_ready():
            success = await self.preload()
            if not success:
                raise RuntimeError(f"NLLB-200 initialization failed: {self.status.error_message}")
    
    async def translate(self, request: TranslationRequest) -> TranslationResponse:
        """Translate using NLLB-200"""
        if not self.is_ready():
            raise RuntimeError("NLLB-200 model not ready. Call preload() first or check status.")
        
        start_time = asyncio.get_event_loop().time()
        
        try:
            source_code = self.lang_code_mapping.get(request.source_lang)
            target_code = self.lang_code_mapping.get(request.target_lang)
            
            if not source_code or not target_code:
                raise ValueError(f"Unsupported language pair: {request.source_lang} → {request.target_lang}")
            
            # Sentence splitting
            try:
                if self.sent_tokenize:
                    sentences = self.sent_tokenize(request.text)
                else:
                    sentences = [request.text]
            except Exception as e:
                logger.warning(f"Sentence tokenization failed: {e}, using whole text")
                sentences = [request.text]
            
            translated_sentences = []
            
            for sentence in sentences:
                if sentence.strip():
                    if self.pipeline is None:
                        raise RuntimeError("NLLB-200 pipeline is not initialized")
                    
                    result = self.pipeline(
                        sentence,
                        src_lang=source_code,
                        tgt_lang=target_code,
                        max_length=400
                        # use_safetensors=False
                    )
                    translated_sentences.append(result[0]['translation_text'])
            
            translated_text = ' '.join(translated_sentences)
            processing_time = asyncio.get_event_loop().time() - start_time
            logger.info(f"NLLB-200 translation completed in {processing_time:.2f}s")
            
            return TranslationResponse(
                translated_text=translated_text,
                source_lang=request.source_lang,
                target_lang=request.target_lang,
                model_used=TranslationModel.NLLB_200,
                confidence_score=0.80,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"NLLB-200 translation failed: {str(e)}")
            raise

class TranslationService:
    """Simplified translation service using only NLLB-200"""
    
    def __init__(self, startup_config: Optional[StartupConfig] = None):
        self.startup_config = startup_config or StartupConfig()
        self.nllb200 = NLLB200Service()
        self.language_registry = LanguageRegistry()
        self.initialized = False
        self.preloaded = False
        self._loading_lock = threading.Lock()
        
        # Translation statistics
        self.usage_stats = {
            'total_translations': 0,
            'successful_translations': 0,
            'failed_translations': 0
        }
    
    def get_model_statuses(self) -> Dict[str, ModelStatus]:
        """Get status of translation model"""
        return {
            'nllb200': self.nllb200.get_status()
        }
    
    def is_ready(self) -> bool:
        """Check if translation model is ready"""
        return self.nllb200.is_ready()
    
    def get_ready_models(self) -> List[str]:
        """Get list of ready model names"""
        return ['nllb200'] if self.nllb200.is_ready() else []
    
    async def preload_models(self, config: Optional[StartupConfig] = None) -> Dict[str, bool]:
        """Preload NLLB-200 model"""
        if self.preloaded:
            logger.info("Model already preloaded")
            return {'nllb200': self.nllb200.is_ready()}
        
        with self._loading_lock:
            if self.preloaded:
                return {'nllb200': self.nllb200.is_ready()}
            
            config = config or self.startup_config
            
            logger.info("Starting NLLB-200 model preloading...")
            start_time = time.time()
            
            if config.memory_check:
                available_memory = check_available_memory()
                logger.info(f"Available memory: {available_memory:.2f} GB")
                
                if available_memory < 2.0:
                    logger.warning(f"Low memory ({available_memory:.2f} GB). Model loading may fail.")
            
            # Load NLLB-200
            try:
                def progress_callback(message: str, progress: float):
                    if config.progress_callback:
                        config.progress_callback(f"NLLB-200: {message}", progress)
                
                success = await asyncio.wait_for(
                    self.nllb200.preload(progress_callback),
                    timeout=config.preload_timeout
                )
                results = {'nllb200': success}
                
            except asyncio.TimeoutError:
                logger.error("NLLB-200 loading timed out")
                results = {'nllb200': False}
            except Exception as e:
                logger.error(f"NLLB-200 loading failed: {e}")
                results = {'nllb200': False}
            
            total_time = time.time() - start_time
            
            if results['nllb200']:
                logger.info(f"NLLB-200 preloading completed successfully in {total_time:.2f}s")
                self.preloaded = True
                self.initialized = True
            else:
                error_msg = "NLLB-200 failed to load"
                logger.error(error_msg)
                if config.fail_fast:
                    raise RuntimeError(error_msg)
            
            return results
    
    async def initialize(self):
        """Initialize method for backward compatibility"""
        if not self.initialized:
            await self.preload_models()
    
    async def translate(self, request: TranslationRequest) -> TranslationResponse:
        """Translate using NLLB-200"""
        if not self.is_ready():
            logger.warning("Model not ready, attempting lazy loading...")
            await self.preload_models()
            
            if not self.is_ready():
                raise RuntimeError("NLLB-200 translation model is not available")
        
        if request.source_lang == request.target_lang:
            return TranslationResponse(
                translated_text=request.text,
                source_lang=request.source_lang,
                target_lang=request.target_lang,
                model_used=TranslationModel.NLLB_200,
                confidence_score=1.0,
                processing_time=0.0
            )
        
        # Track translation attempts
        self.usage_stats['total_translations'] += 1
        
        try:
            result = await self.nllb200.translate(request)
            self.usage_stats['successful_translations'] += 1
            logger.debug("NLLB-200 translation successful")
            return result
        except Exception as e:
            self.usage_stats['failed_translations'] += 1
            logger.error(f"NLLB-200 translation failed: {str(e)}")
            
            # Return original text as fallback
            return TranslationResponse(
                translated_text=request.text,
                source_lang=request.source_lang,
                target_lang=request.target_lang,
                model_used=TranslationModel.NLLB_200,
                confidence_score=0.0,
                processing_time=0.0
            )
    
    def detect_language(self, text: str) -> LanguageCode:
        """Enhanced language detection using Unicode ranges"""
        if re.search(r'[\u0900-\u097F]', text):
            if re.search(r'[ठडढण]', text):
                return LanguageCode.MARATHI
            else:
                return LanguageCode.HINDI
        
        if re.search(r'[\u0980-\u09FF]', text):
            if re.search(r'[ৰৱ]', text):
                return LanguageCode.ASSAMESE
            else:
                return LanguageCode.BENGALI
        
        if re.search(r'[\u0B80-\u0BFF]', text):
            return LanguageCode.TAMIL
        
        if re.search(r'[\u0C00-\u0C7F]', text):
            return LanguageCode.TELUGU
        
        if re.search(r'[\u0C80-\u0CFF]', text):
            return LanguageCode.KANNADA
        
        if re.search(r'[\u0D00-\u0D7F]', text):
            return LanguageCode.MALAYALAM
        
        if re.search(r'[\u0A80-\u0AFF]', text):
            return LanguageCode.GUJARATI
        
        if re.search(r'[\u0A00-\u0A7F]', text):
            return LanguageCode.PUNJABI
        
        if re.search(r'[\u0B00-\u0B7F]', text):
            return LanguageCode.ORIYA
        
        if re.search(r'[\u0600-\u06FF\u0750-\u077F]', text):
            return LanguageCode.URDU
        
        # Check for global languages
        if re.search(r'[¿¡ñáéíóúü]', text):
            return LanguageCode.SPANISH
        
        if re.search(r'[àâäéèêëïîôöùûüÿç]', text):
            return LanguageCode.FRENCH
        
        if re.search(r'[äöüßÄÖÜ]', text):
            return LanguageCode.GERMAN
        
        if re.search(r'[\u4e00-\u9fff]', text):
            return LanguageCode.CHINESE
        
        return LanguageCode.ENGLISH
    
    def get_supported_languages(self) -> Dict[str, Any]:
        """Get supported languages information"""
        statuses = self.get_model_statuses()
        
        # Separate Indian and Global languages
        indian_languages = [
            {
                "code": lang.code.value,
                "name": lang.name,
                "native_name": lang.native_name,
                "script": lang.script,
                "nllb200_supported": lang.code in self.nllb200.lang_code_mapping,
                "nllb200_ready": self.nllb200.is_ready(),
            }
            for lang in self.language_registry.get_indian_languages()
        ]
        
        global_languages = [
            {
                "code": lang.code.value,
                "name": lang.name,
                "native_name": lang.native_name,
                "script": lang.script,
                "nllb200_supported": lang.code in self.nllb200.lang_code_mapping,
                "nllb200_ready": self.nllb200.is_ready(),
            }
            for lang in self.language_registry.get_global_languages()
        ]
        
        all_languages = indian_languages + global_languages
        
        return {
            "indian_languages": indian_languages,
            "global_languages": global_languages,
            "all_languages": all_languages,
            "counts": {
                "total_languages": len(all_languages),
                "indian_languages": len(indian_languages),
                "global_languages": len(global_languages)
            },
            "model_info": {
                "primary_model": "NLLB-200",
                "fallback_model": None,
                "models_available": self.get_ready_models()
            },
            "models_status": {
                "nllb200": {
                    "ready": self.nllb200.is_ready(),
                    "status": statuses['nllb200'].status.value,
                    "loading_time": statuses['nllb200'].loading_time,
                    "memory_usage": statuses['nllb200'].memory_usage,
                    "model_size": statuses['nllb200'].model_size,
                    "error": statuses['nllb200'].error_message,
                }
            },
            "service_status": {
                "preloaded": self.preloaded,
                "ready": self.is_ready(),
                "ready_models": self.get_ready_models(),
                "model_priority": ["NLLB-200"]
            },
            "usage_statistics": self.usage_stats,
            "nltk_status": getattr(self.nllb200, 'nltk_available', False)
        }

# Global translation service instance
def create_translation_service(preload: bool = True) -> TranslationService:
    """Factory function to create translation service"""
    startup_config = StartupConfig(
        preload_models=preload,
        preload_timeout=getattr(settings, 'MODEL_LOADING_TIMEOUT', 300),
        parallel_loading=False,  # Single model, no need for parallel
        max_loading_workers=1,
        fail_fast=getattr(settings, 'TRANSLATION_FAIL_FAST', False),
        memory_check=getattr(settings, 'MEMORY_CHECK_ENABLED', True)
    )
    
    return TranslationService(startup_config)

# Global translation service instance
translation_service = create_translation_service()