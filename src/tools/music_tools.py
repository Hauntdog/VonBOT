"""
Music Player Tool for VonBot.
Provides playback controls for music using browser automation.
"""
import os
import asyncio
import webbrowser
import time
from pathlib import Path
from typing import Dict, Any, Optional
from tools.base import BaseTool
from utils.logger import get_logger
from utils.youtube import get_first_video_url

logger = get_logger(__name__)

# Global state for music player (simple in-memory state)
_music_player_state = {
    "playing": False,
    "url": None,
    "title": None,
    "volume": 100,
    "process": None,
    "browser_tab": None
}


class MusicPlayerTool(BaseTool):
    """
    Tool for playing music from YouTube with control commands.
    Supports: play, pause, stop, volume controls
    """
    
    def get_name(self) -> str:
        return "music_player"
    
    def get_description(self) -> str:
        return """
        Play music from YouTube with full playback controls.
        Commands:
        - play: Play a song by title (opens YouTube in browser)
        - pause: Pause current playback
        - resume: Resume paused playback  
        - stop: Stop playback and close
        - volume [up|down|level]: Adjust volume (up, down, or specific level 0-100)
        """
    
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        command = parameters.get('command', 'play').lower()
        title = parameters.get('title') or parameters.get('query')
        
        global _music_player_state
        
        if command == 'play':
            return await self._play(title)
        elif command == 'pause':
            return self._pause()
        elif command == 'resume':
            return self._resume()
        elif command == 'stop':
            return self._stop()
        elif command == 'volume':
            level = parameters.get('level', parameters.get('value', 'up'))
            return self._volume_control(level)
        else:
            return f"❌ Unknown command: {command}. Available: play, pause, resume, stop, volume"
    
    async def _play(self, title: str) -> str:
        """Play a music video from YouTube."""
        if not title:
            return "❌ Please provide a song title. Example: play 'Shape of You'"
        
        try:
            # Get YouTube URL for the video
            video_url = get_first_video_url(title)
            
            if not video_url:
                return f"❌ Could not find a YouTube video for: {title}"
            
            # Open in browser
            webbrowser.open(video_url)
            
            # Update state
            _music_player_state["playing"] = True
            _music_player_state["url"] = video_url
            _music_player_state["title"] = title
            _music_player_state["browser_tab"] = video_url
            
            return f"🎵 *Now Playing*\n\nTitle: {title}\nURL: {video_url}\n\nThe video has been opened in your default browser. Click play on the YouTube video to start playback."
            
        except Exception as e:
            logger.error(f"Error playing music: {e}")
            return f"❌ Failed to play music: {str(e)}"
    
    def _pause(self) -> str:
        """Pause playback."""
        if not _music_player_state["playing"]:
            return "❌ No music is currently playing."
        
        # Use keyboard shortcut simulation (Ctrl+Space) for YouTube pause
        try:
            import pyautogui
            # Move to center and click pause button area (approximate for YouTube)
            screen_width, screen_height = pyautogui.size()
            pyautogui.click(x=screen_width // 2, y=screen_height // 2 + 100)
            time.sleep(0.5)
            pyautogui.press('space')  # Toggle play/pause
            return "⏸️ Playback paused."
        except ImportError:
            return "⏸️ Pause command sent to browser. Note: Volume/Playback control via automation requires 'pyautogui'. If on Linux, you may also need 'scrot' and a valid DISPLAY environment."
        except Exception as e:
            return f"⏸️ Pause attempt: {str(e)}. Make sure the browser is the active window."
    
    def _resume(self) -> str:
        """Resume playback."""
        if not _music_player_state["url"]:
            return "❌ No music was playing. Use 'play' command first."
        
        try:
            import pyautogui
            pyautogui.press('space')  # Toggle play/pause
            return "▶️ Playback resumed."
        except ImportError:
            return "▶️ Resume command sent. Click on the browser to activate."
        except Exception as e:
            return f"▶️ Resume command sent: {str(e)}"
    
    def _stop(self) -> str:
        """Stop playback and close browser tab."""
        global _music_player_state
        
        if not _music_player_state["url"]:
            return "❌ No music is currently playing."
        
        try:
            # Close the browser tab using keyboard shortcut
            import pyautogui
            # Ctrl+W to close tab (focus on browser first)
            pyautogui.hotkey('ctrl', 'w')
            
            # Reset state
            _music_player_state["playing"] = False
            _music_player_state["url"] = None
            _music_player_state["title"] = None
            
            return "⏹️ Playback stopped and browser tab closed."
        except ImportError:
            # Reset state anyway
            _music_player_state["playing"] = False
            _music_player_state["url"] = None
            _music_player_state["title"] = None
            return "⏹️ Playback stopped. Please close the browser tab manually."
        except Exception as e:
            return f"⏹️ Stop command sent: {str(e)}"
    
    def _volume_control(self, level: str) -> str:
        """Control system volume."""
        try:
            import pyautogui
            
            level = str(level).lower()
            
            if level in ['up', '+', 'increase']:
                # Press volume up key multiple times
                for _ in range(3):
                    pyautogui.press('volumeup')
                return "🔊 Volume increased."
            elif level in ['down', '-', 'decrease']:
                # Press volume down key multiple times
                for _ in range(3):
                    pyautogui.press('volumedown')
                return "🔉 Volume decreased."
            else:
                # Try to set specific volume level
                try:
                    vol_level = int(level)
                    if 0 <= vol_level <= 100:
                        current_vol = _music_player_state["volume"]
                        diff = vol_level - current_vol
                        steps = abs(diff) // 5  # Each keypress ~5%
                        for _ in range(steps):
                            if diff > 0:
                                pyautogui.press('volumeup')
                            else:
                                pyautogui.press('volumedown')
                        _music_player_state["volume"] = vol_level
                        return f"🔈 Volume set to {vol_level}%."
                    else:
                        return "❌ Volume must be between 0-100."
                except ValueError:
                    return "❌ Invalid volume level. Use 'up', 'down', or a number (0-100)."
        except ImportError:
            return "🔈 Volume control requires pyautogui. Install with: pip install pyautogui"
        except Exception as e:
            return f"❌ Volume control error: {str(e)}"


class QuickMusicTool(BaseTool):
    """
    Quick music commands: play, pause, stop, vol+
    """
    
    def get_name(self) -> str:
        return "quick_music"
    
    def get_description(self) -> str:
        return """
        Quick music playback commands.
        Parameters:
        - action: play, pause, stop, vol+, vol-, vol (with value 0-100)
        - query: Song title (required for play action)
        """
    
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        action = parameters.get('action', '').lower()
        query = parameters.get('query')
        
        if action == 'play':
            if not query:
                return "❌ Please specify a song title. Example: play 'Despacito'"
            return await MusicPlayerTool()._play(query)
        elif action == 'pause':
            return MusicPlayerTool()._pause()
        elif action == 'stop':
            return MusicPlayerTool()._stop()
        elif action in ['vol+', 'volup', 'volumeup']:
            return MusicPlayerTool()._volume_control('up')
        elif action in ['vol-', 'voldown', 'volumedown']:
            return MusicPlayerTool()._volume_control('down')
        elif action.startswith('vol'):
            # Extract number from vol50, vol=50, etc.
            import re
            match = re.search(r'(\d+)', action)
            if match:
                level = int(match.group(1))
                return MusicPlayerTool()._volume_control(str(level))
            return "❌ Please specify volume level. Example: vol50"
        else:
            return f"❌ Unknown action: {action}"
