import re
import urllib.parse
import requests

def get_first_video_url(query: str) -> str:
    """
    Search YouTube for a query and return the URL of the first video result.
    """
    try:
        query_encoded = urllib.parse.quote(query)
        url = f"https://www.youtube.com/results?search_query={query_encoded}"
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        html = response.text
        
        video_ids = re.findall(r'/watch\?v=([a-zA-Z0-9_-]{11})', html)
        
        if video_ids:
            # The first one is often the search result
            return f"https://www.youtube.com/watch?v={video_ids[0]}&autoplay=1"
            
        return None
        
    except Exception as e:
        print(f"Error searching YouTube: {e}")
        return None
