import os
import shutil
import sys


path = sys.argv[1]

dirs = os.listdir(path)

for dir in dirs:
    dir_path = os.path.join(path, dir)
    if os.path.isdir(dir_path):
        files = os.listdir(dir_path)
        for file in files:
            file_path = os.path.join(dir_path, file)
            if os.path.isfile(file_path):
                shutil.move(file_path, path)
        os.rmdir(dir_path)  # 删除空目录
    else:
        print(f"Skipping file: {dir_path}")