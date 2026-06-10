"""
Local MCP Inspector launcher.
Yeh script:
1. MCP server start karta hai background mein
2. Local MCP Inspector proxy start karta hai
3. Browser mein Inspector kholta hai

Usage: python start_inspector.py
"""

import subprocess
import sys
import time
import os
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT_SERVER   = 8000
PORT_INSPECTOR = 5173

def check_node():
    try:
        result = subprocess.run(["node", "--version"], capture_output=True, text=True)
        return result.returncode == 0
    except FileNotFoundError:
        return False

def start_server():
    """MCP server alag process mein start karo."""
    venv_python = ROOT / "venv" / "Scripts" / "python.exe"
    python = str(venv_python) if venv_python.exists() else sys.executable

    proc = subprocess.Popen(
        [python, "mcp_server.py", "--inspector"],
        cwd=str(ROOT),
        creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0,
    )
    return proc

def wait_for_server(timeout=15):
    """Server ready hone ka wait karo."""
    import urllib.request
    import urllib.error

    print("⏳ Server ready hone ka wait kar rahe hain...", end="", flush=True)
    for i in range(timeout):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT_SERVER}/health", timeout=1)
            print(" ✅")
            return True
        except Exception:
            print(".", end="", flush=True)
            time.sleep(1)
    print(" ❌ timeout")
    return False

def main():
    print()
    print("=" * 55)
    print("  🎨  P5.js MCP — Local Inspector Launcher")
    print("=" * 55)
    print()

    # Node check
    if not check_node():
        print("❌ Node.js nahi mila!")
        print("   Install karo: https://nodejs.org/en/download")
        sys.exit(1)

    print("✅ Node.js found")
    print()

    # Server start karo
    print("🚀 MCP Server start ho raha hai...")
    server_proc = start_server()

    # Wait
    if not wait_for_server():
        print("❌ Server start nahi hua. Terminal check karo.")
        server_proc.terminate()
        sys.exit(1)

    print()
    print("─" * 55)
    print(f"  Server  : http://127.0.0.1:{PORT_SERVER}")
    print(f"  MCP     : http://127.0.0.1:{PORT_SERVER}/mcp")
    print(f"  Health  : http://127.0.0.1:{PORT_SERVER}/health")
    print("─" * 55)
    print()
    print("🔍 Local Inspector start ho raha hai...")
    print()
    print("  Browser mein yeh URL khulega:")
    print(f"  http://localhost:{PORT_INSPECTOR}")
    print()
    print("  Inspector already configured hai:")
    print("  Transport: Streamable HTTP")
    print(f"  URL      : http://127.0.0.1:{PORT_SERVER}/mcp")
    print()
    print("  Ctrl+C se band karo")
    print("─" * 55)
    print()

    # Local inspector chalao — with pre-configured URL
    try:
        subprocess.run(
            [
                "npx", "--yes",
                "@modelcontextprotocol/inspector",
                "--cli",
                f"http://127.0.0.1:{PORT_SERVER}/mcp",
                "--transport", "streamable-http",
            ],
            cwd=str(ROOT),
        )
    except KeyboardInterrupt:
        pass
    finally:
        print("\n🛑 Shutting down...")
        server_proc.terminate()

if __name__ == "__main__":
    main()
