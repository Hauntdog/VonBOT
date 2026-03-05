"""
Web Server for VonBot Music Interface.
Provides a browser-based interface for music controls with command descriptions.
"""
import asyncio
import threading
from flask import Flask, render_template_string, request, jsonify
from tools.music_tools import MusicPlayerTool, _music_player_state

app = Flask(__name__)

# HTML Template for the music interface
MUSIC_INTERFACE_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>VonBot Music Control</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
            min-height: 100vh;
            color: #fff;
            padding: 20px;
        }
        
        .container {
            max-width: 800px;
            margin: 0 auto;
        }
        
        header {
            text-align: center;
            margin-bottom: 30px;
            padding: 20px;
            background: rgba(255,255,255,0.1);
            border-radius: 15px;
            backdrop-filter: blur(10px);
        }
        
        h1 {
            font-size: 2.5em;
            margin-bottom: 10px;
            background: linear-gradient(90deg, #00d4ff, #7b2cbf);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }
        
        .subtitle {
            color: #aaa;
            font-size: 1.1em;
        }
        
        .section {
            background: rgba(255,255,255,0.05);
            border-radius: 15px;
            padding: 25px;
            margin-bottom: 20px;
            backdrop-filter: blur(5px);
            border: 1px solid rgba(255,255,255,0.1);
        }
        
        .section-title {
            font-size: 1.3em;
            margin-bottom: 20px;
            color: #00d4ff;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        
        .command-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 15px;
        }
        
        .command-card {
            background: rgba(255,255,255,0.08);
            border-radius: 10px;
            padding: 15px;
            border-left: 4px solid #00d4ff;
            transition: transform 0.3s, box-shadow 0.3s;
        }
        
        .command-card:hover {
            transform: translateY(-5px);
            box-shadow: 0 10px 30px rgba(0,212,255,0.2);
        }
        
        .command-name {
            font-weight: bold;
            color: #fff;
            font-size: 1.1em;
            margin-bottom: 8px;
        }
        
        .command-desc {
            color: #bbb;
            font-size: 0.9em;
            line-height: 1.5;
        }
        
        .status-card {
            background: rgba(0,212,255,0.1);
            border-radius: 10px;
            padding: 20px;
            margin-bottom: 20px;
            border: 1px solid rgba(0,212,255,0.3);
        }
        
        .status-indicator {
            display: inline-block;
            width: 12px;
            height: 12px;
            border-radius: 50%;
            margin-right: 10px;
            animation: pulse 2s infinite;
        }
        
        .status-indicator.playing {
            background: #00ff88;
            box-shadow: 0 0 10px #00ff88;
        }
        
        .status-indicator.stopped {
            background: #ff6b6b;
            box-shadow: 0 0 10px #ff6b6b;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        
        .music-form {
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
        }
        
        .music-form input {
            flex: 1;
            padding: 15px;
            border: none;
            border-radius: 10px;
            background: rgba(255,255,255,0.1);
            color: #fff;
            font-size: 1em;
            outline: none;
        }
        
        .music-form input::placeholder {
            color: #888;
        }
        
        .music-form button {
            padding: 15px 30px;
            border: none;
            border-radius: 10px;
            background: linear-gradient(90deg, #00d4ff, #7b2cbf);
            color: #fff;
            font-size: 1em;
            font-weight: bold;
            cursor: pointer;
            transition: transform 0.3s, box-shadow 0.3s;
        }
        
        .music-form button:hover {
            transform: scale(1.05);
            box-shadow: 0 5px 20px rgba(0,212,255,0.4);
        }
        
        .control-buttons {
            display: flex;
            gap: 15px;
            flex-wrap: wrap;
            justify-content: center;
        }
        
        .control-btn {
            padding: 15px 25px;
            border: none;
            border-radius: 10px;
            font-size: 1em;
            font-weight: bold;
            cursor: pointer;
            transition: all 0.3s;
            min-width: 120px;
        }
        
        .control-btn:hover {
            transform: scale(1.05);
        }
        
        .btn-play {
            background: linear-gradient(90deg, #00ff88, #00cc6a);
            color: #1a1a2e;
        }
        
        .btn-pause {
            background: linear-gradient(90deg, #ffaa00, #ff8800);
            color: #1a1a2e;
        }
        
        .btn-stop {
            background: linear-gradient(90deg, #ff6b6b, #ee5a5a);
            color: #fff;
        }
        
        .btn-vol-up {
            background: linear-gradient(90deg, #00d4ff, #00a0cc);
            color: #1a1a2e;
        }
        
        .btn-vol-down {
            background: linear-gradient(90deg, #7b2cbf, #5a1f8e);
            color: #fff;
        }
        
        .volume-display {
            text-align: center;
            padding: 20px;
            background: rgba(255,255,255,0.05);
            border-radius: 10px;
            margin-bottom: 20px;
        }
        
        .volume-bar {
            width: 100%;
            height: 30px;
            background: rgba(255,255,255,0.1);
            border-radius: 15px;
            overflow: hidden;
            margin-top: 10px;
        }
        
        .volume-fill {
            height: 100%;
            background: linear-gradient(90deg, #00d4ff, #7b2cbf);
            transition: width 0.3s;
        }
        
        .volume-text {
            font-size: 1.5em;
            font-weight: bold;
        }
        
        footer {
            text-align: center;
            margin-top: 30px;
            padding: 20px;
            color: #666;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🎵 VonBot Music Control</h1>
            <p class="subtitle">Control your music with simple voice or text commands</p>
        </header>
        
        <!-- Player Status -->
        <div class="status-card">
            <h3 style="margin-bottom: 15px;">📊 Player Status</h3>
            <p>
                <span class="status-indicator {{ 'playing' if playing else 'stopped' }}"></span>
                {{ '🎵 Currently Playing' if playing else '⏸️ Stopped' }}
            </p>
            {% if title %}
            <p style="margin-top: 10px; color: #00d4ff;">{{ title }}</p>
            {% endif %}
            {% if url %}
            <p style="margin-top: 5px; font-size: 0.9em; color: #888;">
                <a href="{{ url }}" target="_blank" style="color: #00d4ff;">{{ url }}</a>
            </p>
            {% endif %}
        </div>
        
        <!-- Play Music Section -->
        <div class="section">
            <h3 class="section-title">▶️ Play Music</h3>
            <form class="music-form" action="/api/music/play" method="POST">
                <input type="text" name="title" placeholder="Enter song title (e.g., 'Shape of You by Ed Sheeran')" required>
                <button type="submit">Play</button>
            </form>
        </div>
        
        <!-- Playback Controls -->
        <div class="section">
            <h3 class="section-title">🎛️ Playback Controls</h3>
            <div class="control-buttons">
                <button class="control-btn btn-play" onclick="controlMusic('resume')">▶️ Resume</button>
                <button class="control-btn btn-pause" onclick="controlMusic('pause')">⏸️ Pause</button>
                <button class="control-btn btn-stop" onclick="controlMusic('stop')">⏹️ Stop</button>
            </div>
        </div>
        
        <!-- Volume Controls -->
        <div class="section">
            <h3 class="section-title">🔊 Volume Control</h3>
            <div class="volume-display">
                <p class="volume-text">🔈 {{ volume }}%</p>
                <div class="volume-bar">
                    <div class="volume-fill" style="width: {{ volume }}%;"></div>
                </div>
            </div>
            <div class="control-buttons">
                <button class="control-btn btn-vol-up" onclick="controlVolume('up')">🔊 Volume Up</button>
                <button class="control-btn btn-vol-down" onclick="controlVolume('down')">🔉 Volume Down</button>
            </div>
        </div>
        
        <!-- Command Reference -->
        <div class="section">
            <h3 class="section-title">📖 Command Reference</h3>
            <div class="command-grid">
                <div class="command-card">
                    <p class="command-name">▶️ Play Music</p>
                    <p class="command-desc">Play a song by providing the title. Opens YouTube in your browser and starts playback.</p>
                </div>
                <div class="command-card">
                    <p class="command-name">⏸️ Pause Music</p>
                    <p class="command-desc">Pause the currently playing music. Use Resume to continue playback.</p>
                </div>
                <div class="command-card">
                    <p class="command-name">▶️ Resume Music</p>
                    <p class="command-desc">Resume playback of previously paused music.</p>
                </div>
                <div class="command-card">
                    <p class="command-name">⏹️ Stop Music</p>
                    <p class="command-desc">Stop playback and close the browser tab completely.</p>
                </div>
                <div class="command-card">
                    <p class="command-name">🔊 Increase Volume</p>
                    <p class="command-desc">Increase system volume by 15% (approximately 3 key presses).</p>
                </div>
                <div class="command-card">
                    <p class="command-name">🔉 Decrease Volume</p>
                    <p class="command-desc">Decrease system volume by 15% (approximately 3 key presses).</p>
                </div>
            </div>
        </div>
        
        <footer>
            <p>🤖 VonBot - Your AI Assistant</p>
            <p style="font-size: 0.9em; margin-top: 5px;">Use Telegram or voice commands for hands-free control</p>
        </footer>
    </div>
    
    <script>
        async function controlMusic(action, extraData = {}) {
            try {
                let url = '/api/music/' + action;
                let options = { method: 'POST' };
                
                if (action === 'play') {
                    const formData = new FormData();
                    formData.append('title', extraData.title);
                    options.body = formData;
                }

                const response = await fetch(url, options);
                const data = await response.json();
                
                if (data.error) {
                    alert('Error: ' + data.error);
                } else {
                    // Show success message and reload to update status
                    console.log(data.message);
                    location.reload();
                }
            } catch (error) {
                alert('Error: ' + error.message);
            }
        }
        
        async function controlVolume(direction) {
            try {
                const response = await fetch('/api/music/volume/' + direction, {
                    method: 'POST'
                });
                const data = await response.json();
                if (data.error) {
                    alert('Error: ' + data.error);
                } else {
                    location.reload();
                }
            } catch (error) {
                alert('Error: ' + error.message);
            }
        }

        // Handle the play form submission
        document.addEventListener('DOMContentLoaded', () => {
            const playForm = document.querySelector('.music-form');
            if (playForm) {
                playForm.addEventListener('submit', async (e) => {
                    e.preventDefault();
                    const titleInput = playForm.querySelector('input[name="title"]');
                    await controlMusic('play', { title: titleInput.value });
                    titleInput.value = '';
                });
            }
        });
    </script>
</body>
</html>
"""


@app.route('/')
def index():
    """Render the music control interface."""
    return render_template_string(
        MUSIC_INTERFACE_TEMPLATE,
        playing=_music_player_state.get('playing', False),
        title=_music_player_state.get('title'),
        url=_music_player_state.get('url'),
        volume=_music_player_state.get('volume', 100)
    )


@app.route('/api/music/play', methods=['POST'])
def play_music():
    """Play music by title."""
    title = request.form.get('title')
    if not title:
        return jsonify({'error': 'Please provide a song title'}), 400
    
    tool = MusicPlayerTool()
    import asyncio
    result = asyncio.run(tool._play(title))
    return jsonify({'message': result})


@app.route('/api/music/pause', methods=['POST'])
def pause_music():
    """Pause playback."""
    tool = MusicPlayerTool()
    result = tool._pause()
    return jsonify({'message': result})


@app.route('/api/music/resume', methods=['POST'])
def resume_music():
    """Resume playback."""
    tool = MusicPlayerTool()
    result = tool._resume()
    return jsonify({'message': result})


@app.route('/api/music/stop', methods=['POST'])
def stop_music():
    """Stop playback."""
    tool = MusicPlayerTool()
    result = tool._stop()
    return jsonify({'message': result})


@app.route('/api/music/volume/<direction>', methods=['POST'])
def volume_control(direction):
    """Control volume up or down."""
    tool = MusicPlayerTool()
    result = tool._volume_control(direction)
    return jsonify({'message': result})


@app.route('/api/status')
def status():
    """Get current player status."""
    return jsonify({
        'playing': _music_player_state.get('playing', False),
        'title': _music_player_state.get('title'),
        'url': _music_player_state.get('url'),
        'volume': _music_player_state.get('volume', 100)
    })


def run_web_server(host='0.0.0.0', port=5000, debug=False):
    """Run the web server in a separate thread."""
    app.run(host=host, port=port, debug=debug, use_reloader=False)


def start_web_server_thread(host='0.0.0.0', port=5000):
    """Start the web server in a background thread."""
    thread = threading.Thread(target=run_web_server, args=(host, port, False), daemon=True)
    thread.start()
    return thread


if __name__ == '__main__':
    print("Starting VonBot Music Control Web Server...")
    print("Open http://localhost:5000 in your browser")
    app.run(host='0.0.0.0', port=5000, debug=True)
