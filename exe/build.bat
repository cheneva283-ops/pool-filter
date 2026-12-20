@echo off
chcp 65001 >nul
rem 本地打包 pool-filter.exe（需先装 Python 3.10+，勾选 Add to PATH）
cd /d %~dp0
python -m pip install --upgrade pyinstaller || goto :fail
python app.py --selftest || goto :fail
python -m PyInstaller --noconfirm --clean pool-filter.spec || goto :fail
echo.
echo 打包完成：dist\pool-filter.exe
pause
exit /b 0
:fail
echo.
echo 打包失败，看上面报错。
pause
exit /b 1
