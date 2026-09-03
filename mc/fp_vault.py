import keyboard
import pyautogui
import time


HOTKEY = "f8"

def on_hotkey():
    MaxCount = 300
    Prefix = 'qqqq'
    c = 0
    while True:
        pyautogui.write('/')
        time.sleep(0.08)
        pyautogui.write(f'player {Prefix}{c} spawn at ~ ~ ~-2',interval=0.04)
        pyautogui.keyDown('enter')
        pyautogui.keyUp('enter')
        time.sleep(0.6)
        pyautogui.write('/')
        time.sleep(0.08)
        pyautogui.write(f'player {Prefix}{c} use continuous',interval=0.04)
        pyautogui.keyDown('enter')
        pyautogui.keyUp('enter')
        c = c + 1
        if c > MaxCount:
            c = 0
        if keyboard.is_pressed("alt"):
            break
        time.sleep(3)

def main():
    print(f"按下 {HOTKEY} 热键后，将开始处理假人")
    keyboard.add_hotkey(HOTKEY, on_hotkey)
    print("程序运行中，按 Ctrl+C 退出。")
    keyboard.wait()

if __name__ == "__main__":
    main()
