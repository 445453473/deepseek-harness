@echo off
REM 仓库统一入口：强制 Python 3（py -3），禁止依赖 PATH 上的 python.exe
py -3 %*
