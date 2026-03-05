import sys
import time
import os

# ANSI Color Palettes
C1 = "\033[38;5;51m"   # Bright Cyan
C2 = "\033[38;5;39m"   # Steel Blue
C3 = "\033[38;5;244m"  # Dark Grey
W  = "\033[97m"        # White
G  = "\033[92m"        # Green
R  = "\033[91m"        # Red
RS = "\033[0m"         # Reset

def slow_print(text, delay=0.01):
    """Adds a 'hacking' typing effect to the text."""
    for char in text:
        sys.stdout.write(char)
        sys.stdout.flush()
        time.sleep(delay)
    print()

def get_robot_head():
    """Returns a more detailed version of your von.jpg logo."""
    # Using a mix of C1 and C2 for a gradient-like effect
    head = f"""
{C1}              .--------.
{C1}         .----| {W}  VON   {C1} |-------
{C2}        /     '--------'                   
{C2}       /   {C1}__________________   {C2} \     
{C2}      /   {C1}/  {W}__          __  {C1}\\   
{C2}     |   {C1}|  [{R}]        [{R}] {C1}  \\ 
{C2}     |   {C1}|   {W}___{C1}/{W}____\\{C1} \\
{C2}     |   {C1}|      {W} ____{C1}      
{C2}          \\   {C1}\\_________________//
{C2}            \\\______________________/
    """
    return head

def display_interface(): # Renamed from main_interface for compatibility with main.py
    # 1. Clear Screen
    os.system('cls' if os.name == 'nt' else 'clear')

    # 2. Display Logo with a quick fade-in effect
    print(get_robot_head())
    
    # 3. The "FatRat" inspired info box
    border = f"{C1}+-------------------------------------------------------+"
    
    slow_print(border, 0.005)
    slow_print(f"{C1}| {W}        >>>  VON-SYSTEMS PROTOCOL TERMINAL  <<<       {C1}|")
    slow_print(border, 0.005)
    
    # Information rows with different colors
    info_rows = [
        (f"{C2}SYSTEM_MODEL", f"{W}NEOS-X9 GEN-3"),
        (f"{C2}OPERATOR    ", f"{W}ADMINISTRATOR"),
        (f"{C2}LINK_STATUS ", f"{G}ENCRYPTED / ACTIVE"),
        (f"{C2}LOCAL_TIME  ", f"{W}{time.strftime('%Y-%m-%d %H:%M:%S')}"),
        (f"{C2}THREAT_LVL  ", f"{R}ZERO"),
    ]

    for label, value in info_rows:
        time.sleep(0.1) # Small pause between rows for effect
        print(f"{C1} [---] {label}: {value} {C1} ".ljust(64) + "[---]")

    print(border)
    
    # 4. Interactive prompt
    print(f"\n{C1}[{W}* {C1}] {W}System Ready.")
    # Removed command input as main.py handles the loop loop
    print(f"{G}von-user@terminal:~$ {RS}", end="")

if __name__ == "__main__":
    try:
        display_interface()
        input() # Pause
    except KeyboardInterrupt:
        print(f"\n{R}Exiting System...{RS}")
        sys.exit()
