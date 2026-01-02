#!/bin/bash

# Configuration
APP_NAME="Focus Reader"
APP_DIR_NAME="focus_reader" # The folder name
INSTALL_DIR="$HOME/.local/share/$APP_DIR_NAME"
DESKTOP_FILE="$HOME/.local/share/applications/focus_reader.desktop"

# Colors for terminal output
GREEN='\033[0;32m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting installation for $APP_NAME...${NC}"

# 1. Clean previous installs
if [ -d "$INSTALL_DIR" ]; then
    echo "Removing previous installation..."
    rm -rf "$INSTALL_DIR"
fi

# 2. Create Directory and Copy Files
echo "Copying files to $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
cp -r * "$INSTALL_DIR"

# 3. Setup Python Virtual Environment
echo "Setting up Python Virtual Environment..."
cd "$INSTALL_DIR" || exit
python3 -m venv venv
source venv/bin/activate

# 4. Install Dependencies
if [ -f "requirements.txt" ]; then
    echo "Installing dependencies..."
    pip install -r requirements.txt
    # Install Pillow for the logo generator if not present
    pip install Pillow 
else
    echo "Warning: requirements.txt not found!"
fi

# 5. Generate Logo (if it doesn't exist yet)
if [ ! -f "assets/logo.png" ]; then
    echo "Generating Logo..."
    if [ -f "assets/generate_logo.py" ]; then
        python assets/generate_logo.py
    fi
fi

# 6. Create .desktop file for Ubuntu Dashboard
echo "Creating Desktop Shortcut..."
cat > "$DESKTOP_FILE" << EOF
[Desktop Entry]
Version=1.0
Name=$APP_NAME
Comment=RSVP Speed Reader
Exec=$INSTALL_DIR/venv/bin/python $INSTALL_DIR/main.py
Icon=$INSTALL_DIR/assets/logo.png
Terminal=false
Type=Application
Categories=Education;Utility;
StartupNotify=true
EOF

# 7. Final Permissions
chmod +x "$DESKTOP_FILE"
chmod +x "$INSTALL_DIR/main.py"

echo -e "${GREEN}Success! $APP_NAME has been installed.${NC}"
echo "You can now search for 'Focus Reader' in your applications menu."