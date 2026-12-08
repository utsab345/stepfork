# Professional order-agent recording.
# Run from the repository root after installing VHS, ttyd, and ffmpeg:
#   vhs scripts/terminal-demo/order-agent-demo.tape

Output assets/stepfork-demo.gif
Require uv

Set Shell bash
Set FontSize 20
Set FontFamily "DejaVu Sans Mono"
Set Columns 120
Set Rows 34
Set Padding 20
Set Margin 12
Set MarginFill "#11131a"
Set Theme "Catppuccin Mocha"
Set WindowBar Colorful
Set CursorBlink false
Set Framerate 24
Set LoopOffset 5%
Set TypingSpeed 25ms

Type "uv run python scripts/terminal-demo/order-agent-demo.py"
Enter
Sleep 8s
Enter
Sleep 8s
Enter
Sleep 8s
Enter
Sleep 8s
Enter
Sleep 8s
Enter
Sleep 8s
Enter
Sleep 8s
Enter
Sleep 5s
