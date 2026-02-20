import json
import datetime
import uuid
import time
import gc
from pathlib import Path
from typing import List, Dict, Optional

from config.settings import settings

class SessionManager:
    """Session Manager using new storage structure under data/users/{username}/sessions/"""
    
    def __init__(self):
        # Sessions are now stored under each user's directory
        pass
    
    def _get_user_sessions_dir(self, username: str) -> Path:
        """Get user-specific sessions directory from settings"""
        return settings.get_user_sessions_directory(username)
    
    def create_title_from_prompt(self, prompt: str) -> str:
        """Create a session title from user prompt"""
        title = prompt.strip().rstrip('.?!')
        if 'about' in title.lower():
            title = title.lower().split('about')[-1]
        title = ''.join(c if c.isalnum() or c.isspace() else ' ' for c in title)
        title = ' '.join(title.split()).title()
        return title[:30].strip()
    
    def get_session_language(self, session_name: str, username: str) -> Optional[str]:
        """Get the current language preference for a session"""
        try:
            user_sessions_dir = self._get_user_sessions_dir(username)
            session_path = user_sessions_dir / f"{session_name}.json"
            
            if session_path.exists():
                with open(session_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if data.get("username") == username:
                        return data.get("session_language")
            return None
        except Exception:
            return None
    
    def set_session_language(self, session_name: str, username: str, language_code: str) -> bool:
        """Set the language preference for a session"""
        try:
            user_sessions_dir = self._get_user_sessions_dir(username)
            session_path = user_sessions_dir / f"{session_name}.json"
            
            if session_path.exists():
                with open(session_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if data.get("username") != username:
                        return False
            else:
                data = {
                    "messages": [],
                    "created_at": datetime.datetime.now().isoformat(),
                    "username": username
                }
            
            data["session_language"] = language_code
            data["language_updated_at"] = datetime.datetime.now().isoformat()
            data["updated_at"] = datetime.datetime.now().isoformat()
            
            # Save atomically
            temp_path = session_path.with_suffix('.tmp')
            with open(temp_path, "w", encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            
            if session_path.exists():
                session_path.unlink()
            temp_path.rename(session_path)
            
            return True
        except Exception:
            return False
    
    def get_session_language_history(self, session_name: str, username: str) -> List[Dict]:
        """Get the history of language changes in a session"""
        try:
            user_sessions_dir = self._get_user_sessions_dir(username)
            session_path = user_sessions_dir / f"{session_name}.json"
            
            if session_path.exists():
                with open(session_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if data.get("username") == username:
                        return data.get("language_history", [])
            return []
        except Exception:
            return []
    
    def add_language_change_to_history(self, session_name: str, username: str, 
                                     from_lang: str, to_lang: str, reason: str = "user_switch") -> bool:
        """Add a language change event to session history"""
        try:
            user_sessions_dir = self._get_user_sessions_dir(username)
            session_path = user_sessions_dir / f"{session_name}.json"
            
            if not session_path.exists():
                return False
            
            with open(session_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if data.get("username") != username:
                    return False
            
            if "language_history" not in data:
                data["language_history"] = []
            
            language_event = {
                "from_language": from_lang,
                "to_language": to_lang,
                "reason": reason,
                "timestamp": datetime.datetime.now().isoformat()
            }
            
            data["language_history"].append(language_event)
            data["updated_at"] = datetime.datetime.now().isoformat()
            
            # Save atomically
            temp_path = session_path.with_suffix('.tmp')
            with open(temp_path, "w", encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            
            if session_path.exists():
                session_path.unlink()
            temp_path.rename(session_path)
            
            return True
        except Exception:
            return False
    
    def create_session(self, name: Optional[str] = None, title: Optional[str] = None, 
                      username: Optional[str] = None, initial_language: Optional[str] = None) -> str:
        """Create a new session with optional initial language"""
        if not username:
            raise ValueError("Username is required to create a session")
        
        if not name:
            name = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        
        user_sessions_dir = self._get_user_sessions_dir(username)
        session_path = user_sessions_dir / f"{name}.json"
        
        if not session_path.exists():
            metadata = {
                "messages": [],
                "created_at": datetime.datetime.now().isoformat(),
                "title": title or name,
                "username": username,
                "session_language": initial_language or "en",
                "language_history": []
            }
            if initial_language and initial_language != "en":
                metadata["language_history"].append({
                    "from_language": "en",
                    "to_language": initial_language,
                    "reason": "initial_detection",
                    "timestamp": datetime.datetime.now().isoformat()
                })
            
            with open(session_path, "w", encoding='utf-8') as f:
                json.dump(metadata, f, indent=2)
        
        return name
    
    def get_sessions(self, username: str) -> List[Dict]:
        """Get all sessions for a user with language information"""
        sessions = []
        user_sessions_dir = self._get_user_sessions_dir(username)
        
        if not user_sessions_dir.exists():
            return sessions
        
        for f in user_sessions_dir.glob("*.json"):
            if f.name.startswith("deleted_"):
                continue
            
            try:
                with open(f, 'r', encoding='utf-8') as file:
                    data = json.load(file)
                    if data.get("username") == username:
                        session_info = {
                            "id": f.stem,
                            "title": data.get("title", f.stem),
                            "created_at": data.get("created_at"),
                            "updated_at": data.get("updated_at", data.get("created_at")),
                            "message_count": len(data.get("messages", [])),
                            "session_language": data.get("session_language", "en"),
                            "language_changes": len(data.get("language_history", []))
                        }
                        sessions.append(session_info)
            except (json.JSONDecodeError, PermissionError, FileNotFoundError, UnicodeDecodeError):
                continue
        
        return sorted(sessions, key=lambda x: x.get("updated_at", ""), reverse=True)
    
    def get_session_messages(self, session_name: str, username: str) -> List[Dict]:
        """Get messages for a specific session"""
        user_sessions_dir = self._get_user_sessions_dir(username)
        session_path = user_sessions_dir / f"{session_name}.json"
        
        if session_path.exists():
            try:
                with open(session_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if data.get("username") != username:
                        return []
                    return data.get("messages", [])
            except (json.JSONDecodeError, PermissionError, FileNotFoundError):
                return []
        return []
    
    def save_session_messages(self, session_name: str, messages: List[Dict], username: str, 
                            title: Optional[str] = None, session_language: Optional[str] = None):
        """Save messages to a session with optional language update"""
        user_sessions_dir = self._get_user_sessions_dir(username)
        session_path = user_sessions_dir / f"{session_name}.json"
        
        try:
            if session_path.exists():
                with open(session_path, "r", encoding='utf-8') as f:
                    data = json.load(f)
                    if data.get("username") != username:
                        return
            else:
                data = {
                    "created_at": datetime.datetime.now().isoformat(),
                    "username": username,
                    "session_language": session_language or "en",
                    "language_history": []
                }
            
            # Track language changes
            old_language = data.get("session_language", "en")
            if session_language and session_language != old_language:
                if "language_history" not in data:
                    data["language_history"] = []
                data["language_history"].append({
                    "from_language": old_language,
                    "to_language": session_language,
                    "reason": "conversation_switch",
                    "timestamp": datetime.datetime.now().isoformat()
                })
            
            data.update({
                "messages": messages,
                "updated_at": datetime.datetime.now().isoformat(),
            })
            
            if title:
                data["title"] = title
            if session_language:
                data["session_language"] = session_language
            
            # Atomic write
            temp_path = session_path.with_suffix('.tmp')
            with open(temp_path, "w", encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            
            if session_path.exists():
                session_path.unlink()
            temp_path.rename(session_path)
            
        except Exception as e:
            temp_path = session_path.with_suffix('.tmp')
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except:
                    pass
            raise e
    
    def delete_session(self, session_name: str, username: str) -> bool:
        """Delete a session"""
        user_sessions_dir = self._get_user_sessions_dir(username)
        session_path = user_sessions_dir / f"{session_name}.json"
        
        if session_path.exists():
            try:
                # Verify ownership
                try:
                    with open(session_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        if data.get("username") != username:
                            return False
                except (json.JSONDecodeError, PermissionError):
                    return False
                
                # Try to delete with retries
                max_retries = 10
                for attempt in range(max_retries):
                    try:
                        session_path.unlink()
                        return True
                    except PermissionError:
                        if attempt < max_retries - 1:
                            time.sleep(0.2)
                            gc.collect()
                            continue
                        else:
                            # Last resort: rename to deleted
                            try:
                                deleted_name = f"deleted_{uuid.uuid4().hex[:8]}_{session_name}.json"
                                deleted_path = user_sessions_dir / deleted_name
                                session_path.rename(deleted_path)
                                try:
                                    deleted_path.unlink()
                                except PermissionError:
                                    pass
                                return True
                            except Exception:
                                raise PermissionError("Cannot delete session file - it may be in use")
                
            except Exception as e:
                raise Exception(f"Could not delete session: {str(e)}")
        return False