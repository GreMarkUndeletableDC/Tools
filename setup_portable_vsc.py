import os
import sys
import json
import shutil
import tempfile
import zipfile
import urllib.request
import winreg
import ctypes
from pathlib import Path


# =========================
# 路径
# =========================

ROOT = Path(__file__).parent.resolve()

CODE = ROOT / "Code.exe"

BIN = ROOT / "bin"

CODE_CMD = BIN / "code.cmd"


# 更新时保护文件
KEEP = {
    "data",
    "bin",
    "setup.py",
    ".portable"
}


# =========================
# 注册表工具
# =========================

def set_reg(path, name, value):

    key = winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        path,
        0,
        winreg.KEY_WRITE
    )

    winreg.SetValueEx(
        key,
        name,
        0,
        winreg.REG_SZ,
        str(value)
    )

    winreg.CloseKey(key)



def delete_reg(path):

    try:
        winreg.DeleteKey(
            winreg.HKEY_CURRENT_USER,
            path
        )

    except FileNotFoundError:
        pass



# =========================
# PATH
# =========================

def broadcast_env():

    ctypes.windll.user32.SendMessageW(
        0xffff,
        0x001A,
        0,
        "Environment"
    )



def add_path():

    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Environment",
        0,
        winreg.KEY_READ |
        winreg.KEY_WRITE
    )


    try:
        old,_ = winreg.QueryValueEx(
            key,
            "Path"
        )

    except:
        old=""


    paths = [
        x for x in old.split(";")
        if x
    ]


    if str(BIN) not in paths:
        paths.append(str(BIN))


    winreg.SetValueEx(
        key,
        "Path",
        0,
        winreg.REG_EXPAND_SZ,
        ";".join(paths)
    )


    winreg.CloseKey(key)

    broadcast_env()



def remove_path():

    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Environment",
        0,
        winreg.KEY_READ |
        winreg.KEY_WRITE
    )


    try:

        old,_ = winreg.QueryValueEx(
            key,
            "Path"
        )

        paths=[
            x for x in old.split(";")
            if x != str(BIN)
        ]


        winreg.SetValueEx(
            key,
            "Path",
            0,
            winreg.REG_EXPAND_SZ,
            ";".join(paths)
        )

    finally:
        winreg.CloseKey(key)



# =========================
# code.cmd
# =========================

def create_code_cmd():

    BIN.mkdir(
        exist_ok=True
    )

    CODE_CMD.write_text(
f"""@echo off
"{CODE}" %*
""",
        encoding="utf-8"
    )



# =========================
# 右键菜单
# =========================

def install_menu():

    icon=str(CODE)


    items=[

        (
        r"Software\Classes\*\shell\VSCodePortable",
        "Open with VS Code",
        "%1"
        ),

        (
        r"Software\Classes\Directory\shell\VSCodePortable",
        "Open Folder with VS Code",
        "%1"
        ),

        (
        r"Software\Classes\Directory\Background\shell\VSCodePortable",
        "Open Folder with VS Code",
        "%V"
        )

    ]


    for key,title,arg in items:


        set_reg(
            key,
            "",
            title
        )


        set_reg(
            key,
            "Icon",
            icon
        )


        set_reg(
            key+r"\command",
            "",
            f'"{CODE}" "{arg}"'
        )



def uninstall_menu():

    delete_reg(
        r"Software\Classes\*\shell\VSCodePortable"
    )

    delete_reg(
        r"Software\Classes\Directory\shell\VSCodePortable"
    )

    delete_reg(
        r"Software\Classes\Directory\Background\shell\VSCodePortable"
    )



# =========================
# 自动更新
# =========================

def download_latest():

    url=(
        "https://api.github.com/"
        "repos/microsoft/vscode/releases/latest"
    )


    req=urllib.request.Request(
        url,
        headers={
            "User-Agent":"VSCodePortableUpdater"
        }
    )


    data=json.loads(
        urllib.request.urlopen(req)
        .read()
    )


    for asset in data["assets"]:

        if asset["name"].endswith(
            "win32-x64.zip"
        ):

            return asset["browser_download_url"]


    raise RuntimeError(
        "zip not found"
    )



def copy_update(src):

    for item in src.iterdir():


        if item.name in KEEP:
            continue


        dst=ROOT/item.name


        if item.is_dir():

            if dst.exists():
                shutil.rmtree(dst)


            shutil.copytree(
                item,
                dst
            )


        else:

            shutil.copy2(
                item,
                dst
            )



def update():

    print(
        "Checking update..."
    )


    url=download_latest()


    tmp=Path(
        tempfile.mkdtemp()
    )


    zipfile_path=tmp/"vscode.zip"


    print(
        "Downloading..."
    )


    urllib.request.urlretrieve(
        url,
        zipfile_path
    )


    extract=tmp/"extract"

    extract.mkdir()


    with zipfile.ZipFile(
        zipfile_path
    ) as z:

        z.extractall(
            extract
        )


    # github zip 通常有外层目录

    dirs=list(
        extract.iterdir()
    )


    if len(dirs)==1 and dirs[0].is_dir():
        src=dirs[0]

    else:
        src=extract


    copy_update(src)


    print(
        "Update finished"
    )



# =========================
# main
# =========================

def install():

    if not CODE.exists():

        raise RuntimeError(
            "Code.exe not found"
        )


    (ROOT/".portable").touch()

    create_code_cmd()

    install_menu()

    add_path()


    print(
        "Installed"
    )



def uninstall():

    uninstall_menu()

    remove_path()

    print(
        "Removed"
    )



if __name__=="__main__":


    if len(sys.argv)<2:

        print(
            "usage:"
        )

        print(
            " install"
        )

        print(
            " uninstall"
        )

        print(
            " update"
        )

        sys.exit()


    cmd=sys.argv[1]


    if cmd=="install":
        install()

    elif cmd=="uninstall":
        uninstall()

    elif cmd=="update":
        update()

    else:
        print(
            "unknown command"
        )