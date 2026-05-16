#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source /opt/homebrew/Caskroom/miniconda/base/etc/profile.d/conda.sh
conda activate apex 2>/dev/null || conda create -n apex python=3.11 -y && conda activate apex
pip install PyQt6 SpeechRecognition sounddevice opencv-python numpy requests --quiet
pgrep -x ollama > /dev/null || (ollama serve &>/tmp/ollama.log & sleep 4)
cat > ~/Desktop/APEX.command << CMD
#!/bin/bash
source /opt/homebrew/Caskroom/miniconda/base/etc/profile.d/conda.sh
conda activate apex
pgrep -x ollama > /dev/null || (ollama serve &>/tmp/ollama.log & sleep 3)
cd "$DIR" && python main.py
CMD
chmod +x ~/Desktop/APEX.command
echo "Launching APEX v8..."
python "$DIR/main.py"
