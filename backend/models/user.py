import hashlib
import json
import datetime
import uuid
import time
import logging
from typing import Optional, Tuple, Dict, Any, Union, List
from pathlib import Path

from config.settings import settings, UserRole, ConfidentialityLevel

logger = logging.getLogger(__name__)

class User:
    """Enhanced User class with language preferences support"""
    
    def __init__(self, username: str, role: UserRole, login_id: Optional[str] = None, 
                 created_at: Optional[str] = None, language_preferences: Optional[Dict[str, Any]] = None):
        if not username or not isinstance(username, str):
            raise ValueError("Username must be a non-empty string")
        
        if not isinstance(role, UserRole):
            raise ValueError(f"Role must be a UserRole enum, got {type(role)}")
        
        self.username = username.strip()
        self.role = role
        self.login_id = login_id or self._generate_login_id()
        self.created_at = created_at or datetime.datetime.now().isoformat()
        
        if language_preferences is None:
            self.language_preferences = self._default_language_preferences()
        elif isinstance(language_preferences, dict):
            self.language_preferences = self._validate_language_preferences(language_preferences)
        else:
            logger.warning(f"Invalid language_preferences type: {type(language_preferences)}, using defaults")
            self.language_preferences = self._default_language_preferences()
    
    def _generate_login_id(self) -> str:
        """Generate a unique LoginID for the user"""
        return str(uuid.uuid4())
    
    def _default_language_preferences(self) -> Dict[str, Any]:
        """Get default language preferences"""
        return {
            'preferred_language': 'en',
            'auto_detect_input': True,
            'fallback_language': 'en',
            'indian_language_priority': ['hi', 'bn', 'ta', 'te', 'mr'],
            'translation_quality_preference': 'balanced',
            'last_updated': datetime.datetime.now().isoformat()
        }
    
    def _validate_language_preferences(self, preferences: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and clean language preferences"""
        defaults = self._default_language_preferences()
        validated = defaults.copy()
        
        if not isinstance(preferences, dict):
            return defaults
        
        try:
            if 'preferred_language' in preferences:
                pref_lang = preferences['preferred_language']
                if isinstance(pref_lang, str) and pref_lang.strip():
                    validated['preferred_language'] = pref_lang.strip()
            
            if 'auto_detect_input' in preferences:
                auto_detect = preferences['auto_detect_input']
                if isinstance(auto_detect, bool):
                    validated['auto_detect_input'] = auto_detect
                elif isinstance(auto_detect, str):
                    validated['auto_detect_input'] = auto_detect.lower() in ('true', '1', 'yes')
            
            if 'fallback_language' in preferences:
                fallback = preferences['fallback_language']
                if isinstance(fallback, str) and fallback.strip():
                    validated['fallback_language'] = fallback.strip()
            
            if 'indian_language_priority' in preferences:
                priority = preferences['indian_language_priority']
                if isinstance(priority, list):
                    valid_langs = [lang for lang in priority if isinstance(lang, str) and lang.strip()]
                    if valid_langs:
                        validated['indian_language_priority'] = valid_langs
            
            if 'translation_quality_preference' in preferences:
                quality = preferences['translation_quality_preference']
                if isinstance(quality, str) and quality in ['speed', 'balanced', 'accuracy']:
                    validated['translation_quality_preference'] = quality
            
            validated['last_updated'] = datetime.datetime.now().isoformat()
            
        except Exception as e:
            logger.error(f"Error validating language preferences: {e}")
            return defaults
        
        return validated
    
    def get_preferred_language(self) -> str:
        """Get user's preferred response language"""
        return self.language_preferences.get('preferred_language', 'en')
    
    def set_preferred_language(self, language_code: str) -> None:
        """Set user's preferred response language"""
        if isinstance(language_code, str) and language_code.strip():
            self.language_preferences['preferred_language'] = language_code.strip()
            self.language_preferences['last_updated'] = datetime.datetime.now().isoformat()
    
    def get_auto_detect_setting(self) -> bool:
        """Get auto-detect input language setting"""
        return self.language_preferences.get('auto_detect_input', True)
    
    def set_auto_detect_setting(self, enabled: bool) -> None:
        """Set auto-detect input language setting"""
        if isinstance(enabled, bool):
            self.language_preferences['auto_detect_input'] = enabled
            self.language_preferences['last_updated'] = datetime.datetime.now().isoformat()
    
    def update_language_preferences(self, preferences: Dict[str, Any]) -> None:
        """Update multiple language preferences"""
        if not isinstance(preferences, dict):
            return
        
        allowed_keys = {
            'preferred_language', 'auto_detect_input', 'fallback_language',
            'indian_language_priority', 'translation_quality_preference'
        }
        
        updates = {k: v for k, v in preferences.items() if k in allowed_keys}
        if updates:
            validated_updates = self._validate_language_preferences(
                {**self.language_preferences, **updates}
            )
            self.language_preferences = validated_updates
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert user object to dictionary"""
        return {
            'username': str(self.username),
            'role': str(self.role.value),
            'login_id': str(self.login_id),
            'created_at': str(self.created_at),
            'language_preferences': dict(self.language_preferences) if self.language_preferences else {}
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Optional['User']:
        """Create user object from dictionary"""
        if not isinstance(data, dict):
            logger.error(f"from_dict requires dict, got {type(data)}")
            return None
        
        try:
            username = data.get('username')
            if not isinstance(username, str) or not username.strip():
                logger.error("Invalid or missing username in user data")
                return None
            
            role_value = data.get('role')
            if not isinstance(role_value, str):
                logger.error(f"Invalid role type in user data: {type(role_value)}")
                return None
            
            try:
                role = UserRole(role_value)
            except ValueError as e:
                logger.error(f"Invalid role value '{role_value}': {e}")
                return None
            
            login_id = data.get('login_id')
            if login_id is not None and not isinstance(login_id, str):
                logger.warning(f"Invalid login_id type: {type(login_id)}, will generate new one")
                login_id = None
            
            created_at = data.get('created_at')
            if created_at is not None and not isinstance(created_at, str):
                logger.warning(f"Invalid created_at type: {type(created_at)}, using current time")
                created_at = None
            
            language_preferences = data.get('language_preferences')
            if language_preferences is not None and not isinstance(language_preferences, dict):
                logger.warning(f"Invalid language_preferences type: {type(language_preferences)}, using defaults")
                language_preferences = None
            
            user = cls(
                username=username,
                role=role,
                login_id=login_id,
                created_at=created_at,
                language_preferences=language_preferences
            )
            
            return user
            
        except Exception as e:
            logger.error(f"Failed to create user from dict: {e}")
            return None
    
    def __str__(self) -> str:
        return f"User(username={self.username}, role={self.role.value}, lang={self.get_preferred_language()})"


class UserManager:
    """User Manager with per-user directory storage"""
    
    def __init__(self):
        self.users_base_dir = settings.USERS_BASE_DIR
        self._ensure_base_dir()
    
    def _ensure_base_dir(self):
        """Ensure base users directory exists"""
        try:
            self.users_base_dir.mkdir(exist_ok=True, parents=True)
        except Exception as e:
            logger.error(f"Failed to create users base directory: {e}")
            raise
    
    def _get_user_info_path(self, username: str) -> Path:
        """Get the path to user's info file"""
        return settings.get_user_info_path(username)
    
    def _hash_password(self, password: str) -> str:
        """Hash a password for storing"""
        if not isinstance(password, str) or not password:
            raise ValueError("Password must be a non-empty string")
        return hashlib.sha256(password.encode('utf-8')).hexdigest()
    
    def _load_user_data(self, username: str) -> Optional[Dict[str, Any]]:
        """Load a single user's data from their directory"""
        try:
            user_info_path = self._get_user_info_path(username)
            
            if not user_info_path.exists():
                return None
            
            with open(user_info_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Ensure it has required fields
            if not isinstance(data, dict):
                logger.error(f"Invalid user data format for {username}")
                return None
            
            return data
            
        except Exception as e:
            logger.error(f"Error loading user data for {username}: {e}")
            return None
    
    def _save_user_data(self, username: str, user_data: Dict[str, Any]):
        """Save a single user's data to their directory"""
        try:
            # Ensure user directory exists
            user_dir = settings.get_user_directory(username)
            user_info_path = self._get_user_info_path(username)
            
            # Add metadata
            user_data['last_updated'] = datetime.datetime.now().isoformat()
            
            # Atomic write
            temp_path = user_info_path.with_suffix('.tmp')
            with open(temp_path, "w", encoding='utf-8') as f:
                json.dump(user_data, f, indent=4, ensure_ascii=False)
            
            if user_info_path.exists():
                user_info_path.unlink()
            temp_path.rename(user_info_path)
            
        except Exception as e:
            # Ensure user_info_path is defined
            user_info_path = self._get_user_info_path(username)
            temp_path = user_info_path.with_suffix('.tmp')
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except:
                    pass
            logger.error(f"Error saving user data for {username}: {e}")
            raise
    
    def _user_exists(self, username: str) -> bool:
        """Check if a user exists"""
        return self._get_user_info_path(username).exists()
    
    def _generate_unique_login_id(self) -> str:
        """Generate a unique LoginID"""
        max_attempts = 10
        
        for attempt in range(max_attempts):
            login_id = str(uuid.uuid4())
            
            # Check if this login_id already exists
            if not self._login_id_exists(login_id):
                return login_id
        
        # Fallback: timestamp-based ID
        timestamp = str(int(time.time() * 1000000))
        random_hex = uuid.uuid4().hex[:8]
        return f"LID_{timestamp}_{random_hex}"
    
    def _login_id_exists(self, login_id: str) -> bool:
        """Check if a login_id already exists"""
        try:
            for user_dir in self.users_base_dir.iterdir():
                if user_dir.is_dir():
                    user_info_path = user_dir / "user_info.json"
                    if user_info_path.exists():
                        try:
                            with open(user_info_path, 'r', encoding='utf-8') as f:
                                data = json.load(f)
                                if data.get('login_id') == login_id:
                                    return True
                        except:
                            continue
            return False
        except Exception:
            return False
    
    def register_user(self, username: str, password: str, role: UserRole, 
                     language_preferences: Optional[Dict[str, Any]] = None) -> Tuple[bool, str]:
        """Register a new user"""
        try:
            if not isinstance(username, str) or not username.strip():
                return False, "Username must be a non-empty string"
            
            if not isinstance(password, str) or len(password) < 6:
                return False, "Password must be at least 6 characters long"
            
            if not isinstance(role, UserRole):
                return False, "Invalid role type"
            
            username = username.strip()
            
            if self._user_exists(username):
                return False, "Username already exists"
            
            # Create user object
            login_id = self._generate_unique_login_id()
            created_at = datetime.datetime.now().isoformat()
            
            user = User(username, role, login_id, created_at, language_preferences)
            
            # Prepare user data
            user_data = user.to_dict()
            user_data['password'] = self._hash_password(password)
            
            # Save user data
            self._save_user_data(username, user_data)
            
            logger.info(f"User '{username}' registered with role '{role.value}'")
            return True, f"User registered successfully with LoginID: {login_id}"
            
        except Exception as e:
            logger.error(f"Error registering user: {e}")
            return False, f"Registration failed: {str(e)}"
    
    def authenticate(self, username: str, password: str) -> Tuple[bool, Optional[str], Optional[UserRole]]:
        """Authenticate a user"""
        try:
            if not isinstance(username, str) or not username.strip():
                return False, "Username cannot be empty", None
            
            if not isinstance(password, str) or not password:
                return False, "Password cannot be empty", None
            
            username = username.strip()
            
            if not self._user_exists(username):
                return False, "Invalid username or password", None
            
            user_data = self._load_user_data(username)
            if not user_data:
                return False, "Invalid user data", None
            
            if user_data.get("password") != self._hash_password(password):
                return False, "Invalid username or password", None
            
            try:
                role = UserRole(user_data.get("role"))
            except (ValueError, TypeError):
                return False, "Invalid user role", None
            
            logger.info(f"User '{username}' authenticated successfully")
            return True, None, role
            
        except Exception as e:
            logger.error(f"Error authenticating user: {e}")
            return False, "Authentication failed", None
    
    def get_user(self, username: str) -> Optional[User]:
        """Get a User object"""
        try:
            if not isinstance(username, str) or not username.strip():
                return None
            
            username = username.strip()
            
            if not self._user_exists(username):
                return None
            
            user_data = self._load_user_data(username)
            if not user_data:
                return None
            
            return User.from_dict(user_data)
            
        except Exception as e:
            logger.error(f"Error getting user: {e}")
            return None
    
    def get_user_role(self, username: str) -> Optional[UserRole]:
        """Get the role of a user"""
        user = self.get_user(username)
        return user.role if user else None
    
    def get_user_by_login_id(self, login_id: str) -> Optional[User]:
        """Get user by LoginID"""
        try:
            if not isinstance(login_id, str) or not login_id.strip():
                return None
            
            login_id = login_id.strip()
            
            # Search through all user directories
            for user_dir in self.users_base_dir.iterdir():
                if user_dir.is_dir():
                    user_info_path = user_dir / "user_info.json"
                    if user_info_path.exists():
                        try:
                            with open(user_info_path, 'r', encoding='utf-8') as f:
                                data = json.load(f)
                                if data.get('login_id') == login_id:
                                    return User.from_dict(data)
                        except Exception:
                            continue
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting user by login ID: {e}")
            return None
    
    def update_user_language_preferences(self, username: str, 
                                       preferences: Dict[str, Any]) -> Tuple[bool, str]:
        """Update user's language preferences"""
        try:
            if not isinstance(username, str) or not username.strip():
                return False, "Username cannot be empty"
            
            if not isinstance(preferences, dict):
                return False, "Preferences must be a dictionary"
            
            username = username.strip()
            
            if not self._user_exists(username):
                return False, "User not found"
            
            user_data = self._load_user_data(username)
            if not user_data:
                return False, "Failed to load user data"
            
            # Get current user and update preferences
            current_user = User.from_dict(user_data)
            if not current_user:
                return False, "Failed to parse user data"
            
            current_user.update_language_preferences(preferences)
            
            # Save back to file
            user_data_to_save = current_user.to_dict()
            user_data_to_save['password'] = user_data['password']  # Preserve password
            self._save_user_data(username, user_data_to_save)
            
            updated_keys = list(preferences.keys())
            logger.info(f"Updated language preferences for user '{username}': {updated_keys}")
            
            return True, f"Language preferences updated: {', '.join(updated_keys)}"
            
        except Exception as e:
            logger.error(f"Error updating language preferences: {e}")
            return False, f"Update failed: {str(e)}"
    
    def get_user_language_preferences(self, username: str) -> Optional[Dict[str, Any]]:
        """Get user's language preferences"""
        try:
            user = self.get_user(username)
            if user and hasattr(user, 'language_preferences'):
                return user.language_preferences.copy()
            return None
        except Exception as e:
            logger.error(f"Error getting language preferences: {e}")
            return None
    
    def get_all_users(self) -> List[dict]:
        """Get all users"""
        try:
            users_list = []
            
            for user_dir in self.users_base_dir.iterdir():
                if user_dir.is_dir():
                    user_info_path = user_dir / "user_info.json"
                    if user_info_path.exists():
                        try:
                            with open(user_info_path, 'r', encoding='utf-8') as f:
                                data = json.load(f)
                                user_info = {
                                    'username': data.get('username', user_dir.name),
                                    'role': data.get('role'),
                                    'login_id': data.get('login_id'),
                                    'created_at': data.get('created_at'),
                                    'has_login_id': bool(data.get('login_id')),
                                    'preferred_language': data.get('language_preferences', {}).get('preferred_language', 'en'),
                                    'auto_detect_enabled': data.get('language_preferences', {}).get('auto_detect_input', True)
                                }
                                users_list.append(user_info)
                        except Exception as e:
                            logger.warning(f"Error loading user from {user_dir}: {e}")
                            continue
            
            return users_list
            
        except Exception as e:
            logger.error(f"Error getting all users: {e}")
            return []
    
    def _load_users(self) -> Dict[str, Any]:
        """Legacy method for compatibility - returns dict of all users"""
        users_dict = {}
        
        try:
            for user_dir in self.users_base_dir.iterdir():
                if user_dir.is_dir():
                    username = user_dir.name
                    user_data = self._load_user_data(username)
                    if user_data:
                        users_dict[username] = user_data
        except Exception as e:
            logger.error(f"Error in _load_users: {e}")
        
        return {"users": users_dict}
    
    @staticmethod
    def can_access_document(user_role: UserRole, doc_level: ConfidentialityLevel) -> bool:
        """Check if a user can access a document based on their role"""
        if not isinstance(user_role, UserRole) or not isinstance(doc_level, ConfidentialityLevel):
            return False
        
        access_matrix = {
            UserRole.ADMIN: [ConfidentialityLevel.LOW, ConfidentialityLevel.MEDIUM, ConfidentialityLevel.HIGH],
            UserRole.AI_TEAM: [ConfidentialityLevel.LOW, ConfidentialityLevel.MEDIUM],
            UserRole.BACKEND_TEAM: [ConfidentialityLevel.LOW]
        }
        return doc_level in access_matrix.get(user_role, [])
    
    @staticmethod
    def can_upload_document(user_role: UserRole, doc_level: ConfidentialityLevel) -> bool:
        """
        Check if a user can upload a document with a specific confidentiality level
        
        Upload permissions:
        - ADMIN: Can upload LOW, MEDIUM, and HIGH confidentiality documents
        - AI_TEAM: Can upload LOW and MEDIUM confidentiality documents
        - BACKEND_TEAM: Can upload only LOW confidentiality documents
        
        Args:
            user_role: The role of the user attempting to upload
            doc_level: The confidentiality level of the document to upload
            
        Returns:
            bool: True if user can upload document with this confidentiality level
        """
        if not isinstance(user_role, UserRole) or not isinstance(doc_level, ConfidentialityLevel):
            logger.warning(f"Invalid types for upload check: role={type(user_role)}, level={type(doc_level)}")
            return False
        
        # Define upload permissions matrix
        upload_permissions = {
            UserRole.ADMIN: [ConfidentialityLevel.LOW, ConfidentialityLevel.MEDIUM, ConfidentialityLevel.HIGH],
            UserRole.AI_TEAM: [ConfidentialityLevel.LOW, ConfidentialityLevel.MEDIUM],
            UserRole.BACKEND_TEAM: [ConfidentialityLevel.LOW]
        }
        
        allowed_levels = upload_permissions.get(user_role, [])
        can_upload = doc_level in allowed_levels
        
        if not can_upload:
            logger.info(f"Upload denied: {user_role.value} cannot upload {doc_level.value} documents")
        
        return can_upload
    
    @staticmethod
    def get_allowed_confidentiality_levels(role: UserRole) -> list[str]:
        """Get allowed confidentiality levels based on user role"""
        if not isinstance(role, UserRole):
            return []
        
        if role == UserRole.ADMIN:
            return [level.value for level in ConfidentialityLevel]
        elif role == UserRole.AI_TEAM:
            return [ConfidentialityLevel.LOW.value, ConfidentialityLevel.MEDIUM.value]
        else:
            return [ConfidentialityLevel.LOW.value]
    
    def get_user_count(self) -> int:
        """Get total number of registered users"""
        try:
            count = 0
            for user_dir in self.users_base_dir.iterdir():
                if user_dir.is_dir() and (user_dir / "user_info.json").exists():
                    count += 1
            return count
        except Exception:
            return 0