#!/bin/bash
set -e

echo "================================================"
echo "Spike AI Multi-Agent System - Deployment Script"
echo "================================================"

# Get the directory where the script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "[1/5] Setting up Python virtual environment..."

# Check if Python is available
if command -v python3 &> /dev/null; then
    PYTHON=python3
elif command -v python &> /dev/null; then
    PYTHON=python
else
    echo "ERROR: Python not found. Please install Python 3.9+"
    exit 1
fi

echo "Using Python: $($PYTHON --version)"

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    $PYTHON -m venv .venv
fi

# Activate virtual environment
echo "[2/5] Activating virtual environment..."
source .venv/bin/activate

# Upgrade pip
echo "[3/5] Upgrading pip..."
pip install --upgrade pip --quiet

# Install dependencies
echo "[4/5] Installing dependencies..."
pip install -r requirements.txt --quiet

# Check for credentials file
if [ ! -f "credentials.json" ]; then
    echo ""
    echo "WARNING: credentials.json not found!"
    echo "The application will start but agents requiring Google credentials will be unavailable."
    echo "Please place your Google service account credentials.json in the project root."
    echo ""
fi

# Start the server
echo "[5/5] Starting server on port 8080..."
echo ""
echo "================================================"
echo "Server starting at http://localhost:8080"
echo "API Documentation: http://localhost:8080/docs"
echo "================================================"
echo ""

# Start uvicorn in background
nohup .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8080 --log-level info > server.log 2>&1 &

# Store the PID
echo $! > .server.pid

echo "Server started in background (PID: $(cat .server.pid))"
echo "Logs: tail -f server.log"
echo ""

# Wait a moment for server to start
sleep 3

# Check if server is running
if curl -s http://localhost:8080/ > /dev/null 2>&1; then
    echo "✓ Server is running and healthy!"
else
    echo "⚠ Server may still be starting. Check server.log for details."
fi
