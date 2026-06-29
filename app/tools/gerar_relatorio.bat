@echo off
set /p HASH="Digite o hash do commit (ex: 59e012b): "
set "OUT=%CD%\analise_%HASH%.txt"

echo Gerando relatorio para o commit %HASH%...

(
  echo === COMMIT METADATA ===
  git --no-pager show -s --format=fuller %HASH%
  echo.
  echo === FILES (name-status) ===
  git --no-pager show --name-status --pretty="" %HASH%
  echo.
  echo === STATS (numstat) ===
  git --no-pager show --numstat --pretty="" %HASH%
) > "%OUT%" 2>&1

echo.
echo Sucesso! Arquivo salvo como: analise_%HASH%.txt
pause