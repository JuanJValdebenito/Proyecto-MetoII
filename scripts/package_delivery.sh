#!/bin/bash
#
# package_delivery.sh : arma, prueba, valida y empaqueta la entrega plana
#
# Programmer: Maximiliano Correa Valdes
#             Juan Valdebenito Sanhueza
#
# Santiago de Chile, 16/12/2026
#
# Uso, desde cualquier carpeta: bash scripts/package_delivery.sh [NombreEntrega]
#    NombreEntrega   por defecto MCorreaVJValdebenitoS
#    RUN_SLOW=1      test-run.sh corre tambien sus pruebas lentas
#
# 1. Copia los archivos de la entrega (PATTERNS) a un directorio plano
#    <NombreEntrega>/ en una carpeta temporal de Linux, con permisos 644.
#    No se arma en dist/: en un disco de Windows montado en WSL (/mnt/g)
#    chmod no tiene efecto y todo aparece con permisos 777.
# 2. Valida ese directorio (reglas de la seccion 4 del plan), audita las
#    normas de C de los .c y .h copiados y revisa los res-*.txt: deben
#    estar completos y venir de la medicion (ni QUICK=1 ni WSL).
# 3. Compila ratmaze.exe (-O2) y ratmaze-O0.exe (-O0) con -Werror, corre
#    test-run.sh con las rutas por defecto, prueba los scripts de
#    experimentos con QUICK=1 (sus res-*.txt y figuras van a la carpeta
#    temporal) y exp-plot.py con los res-*.txt de la entrega, borra los
#    binarios y comprueba que no quedaron otros archivos ni temporales en
#    /tmp.
# 4. Valida de nuevo, crea <NombreEntrega>.tgz con tar -czf desde el
#    directorio padre, verifica el .tgz (un solo nivel, permisos 644 y el
#    mismo contenido) y lo deja en dist/.
# Termina con codigo 0 solo si todo pasa. Al empezar borra el .tgz de una
# corrida anterior: si esta falla, en dist/ no queda una entrega vieja.

NAME=${1:-MCorreaVJValdebenitoS}
ROOT=$(cd "$(dirname "$0")/.." && pwd) || exit 1
WORK=$(mktemp -d /tmp/ratmaze-pkg.XXXXXX) || exit 1
trap 'rm -rf "$WORK"' EXIT
STAGE="$WORK/$NAME"

# Archivos de la entrega, relativos a la raiz del proyecto. Un patron sin
# coincidencias se omite: experiments/ y paper/ se llenan en la fase final
PATTERNS=(README 'src/*.c' 'src/*.h' 'tests/test-*'
          'experiments/scripts/exp-*' 'experiments/data/res-*.txt'
          'paper/paper-*.tex' 'paper/paper-*.bib' 'paper/paper-*.pdf' 'paper/fig-*.pdf'
          paper/IEEEtran.cls paper/IEEEtran.bst)
# Sin estos no se puede compilar ni probar
REQUIRED=(README ratmaze.c mazedef.h mazeoper.h mazesolve.h test-run.sh)
# Los agrega la fase final (experimentos y articulo)
FINAL=('exp-*.sh' exp-plot.py 'res-*.txt' 'fig-*.pdf' paper-ratmaze.tex paper-refs.bib
       paper-ratmaze.pdf IEEEtran.cls IEEEtran.bst)

shopt -s nullglob nocasematch

# fail <mensaje>: termina con codigo 1 (la carpeta temporal se borra al salir)
fail() {
   echo "package_delivery.sh: ERROR: $*" >&2
   exit 1
}

# validate <directorio>: imprime cada archivo que la entrega no admite y
# devuelve 1 si encontro alguno
validate() {
   local d=$1 f b why bad
   bad=0
   while IFS= read -r -d '' f; do
      b=${f##*/}
      why=""
      if [ -L "$f" ] || [ ! -f "$f" ]; then
         why="no es un archivo regular (subdirectorio, enlace u otro)"
      else
         case $b in
            .*) why="archivo oculto" ;;
            *:Zone.Identifier) why="flujo Zone.Identifier de Windows" ;;
            *.gz|*.tgz|*.zip|*.bz2|*.xz|*.7z|*.tar|*.rar) why="archivo comprimido" ;;
            *.exe|a.out|*.o|*.pyc) why="ejecutable u objeto" ;;
            *~|*.swp|\#*\#|*.bak) why="respaldo" ;;
            *.aux|*.log|*.out|*.toc|*.bbl|*.blg|*.fls|*.fdb_latexmk) why="intermedio de LaTeX" ;;
         esac
         if [ -z "$why" ] && [ "$(head -c 4 "$f" | od -An -tx1 | tr -d ' \n')" = 7f454c46 ]; then
            why="ejecutable (cabecera ELF)"
         fi
         if [ -z "$why" ] && [ "$(stat -c %a "$f")" != 644 ]; then
            why="permisos $(stat -c %a "$f") (se esperaba 644)"
         fi
         if [ -z "$why" ] && [[ $b == *.sh ]] && grep -q $'\r' "$f"; then
            why="finales de linea \\r\\n (bash falla con ellos)"
         fi
      fi
      if [ -n "$why" ]; then
         echo "   $b: $why"
         bad=1
      fi
   done < <(find "$d" -mindepth 1 -print0)
   return $bad
}

# 1. Directorio plano con permisos 644
echo "== Armando $STAGE"
rm -f "$ROOT/dist/$NAME.tgz"
mkdir "$STAGE" || fail "no se pudo crear $STAGE"
cd "$ROOT" || fail "no se pudo entrar a $ROOT"
for p in "${PATTERNS[@]}"; do
   for f in $p; do
      [ -e "$f" ] || [ -L "$f" ] || continue
      b=${f##*/}
      [ -e "$STAGE/$b" ] && fail "hay dos archivos $b: la entrega plana no admite nombres repetidos"
      cp -P "$f" "$STAGE/$b" || fail "no se pudo copiar $f"
   done
done
find "$STAGE" -mindepth 1 -maxdepth 1 -type f -exec chmod 644 {} +
chmod 755 "$STAGE"
for b in "${REQUIRED[@]}"; do
   [ -f "$STAGE/$b" ] || fail "falta $b"
done
missing=""
for p in "${FINAL[@]}"; do
   m=("$STAGE"/$p)
   [ ${#m[@]} -gt 0 ] && [ -e "${m[0]}" ] || missing="$missing $p"
done
ls -A "$STAGE" > "$WORK/files.txt"
echo "   $(wc -l < "$WORK/files.txt") archivos"

# 2. Validacion y auditoria de normas
echo "== Validando el directorio"
validate "$STAGE" || fail "la entrega tiene archivos que no admite (arriba)"
echo "== Auditando las normas de C"
python3 "$ROOT/scripts/check_norms.py" --strict "$STAGE" || fail "la auditoria de normas encontro problemas"
echo "== Revisando los datos de los experimentos"
for f in "$STAGE"/res-*.txt; do
   b=${f##*/}
   tail -n 1 "$f" | grep -q '^# fin:' || fail "$b esta incompleto (falta la linea '# fin'): repita su experimento"
   grep -q 'QUICK=1' "$f" && fail "$b viene de una prueba con QUICK=1, no de la medicion"
done
if [ -f "$STAGE/res-env.txt" ]; then
   grep -q '^aviso: WSL' "$STAGE/res-env.txt" && fail "res-env.txt indica WSL: las mediciones se toman en Linux nativo"
   grep '^aviso:' "$STAGE/res-env.txt" | sed 's/^/   AVISO de res-env.txt: /'
fi

# 3. Compilacion y pruebas dentro del directorio, con las rutas por defecto
echo "== Compilando con -O2 y con -O0"
cd "$STAGE" || fail "no se pudo entrar a $STAGE"
gcc -std=gnu17 -Wall -Wextra -Werror -O2 -o ratmaze.exe ratmaze.c || fail "la compilacion con -O2 fallo"
gcc -std=gnu17 -Wall -Wextra -Werror -O0 -o ratmaze-O0.exe ratmaze.c || fail "la compilacion con -O0 fallo"
echo "== Corriendo test-run.sh"
tmp_before=$(find /tmp -maxdepth 1 -name 'ratmaze-test.*' | wc -l)
env -u BIN_DIR -u DATA_DIR -u OUT_DIR bash test-run.sh || fail "test-run.sh tiene pruebas fallidas"
tmp_after=$(find /tmp -maxdepth 1 -name 'ratmaze-test.*' | wc -l)
[ "$tmp_after" -le "$tmp_before" ] || fail "test-run.sh dejo temporales en /tmp"
if [ -f exp-all.sh ]; then
   echo "== Probando los scripts de experimentos con QUICK=1"
   tmp_before=$(find /tmp -maxdepth 1 -name 'ratmaze-exp.*' | wc -l)
   if ! env -u BIN_DIR -u DATA_DIR QUICK=1 CPU=0 OUT_DIR="$WORK/quick" bash exp-all.sh > "$WORK/quick.log" 2>&1; then
      tail -n 20 "$WORK/quick.log"
      fail "exp-all.sh fallo con QUICK=1 (arriba)"
   fi
   if ! DATA_DIR="$WORK/quick" OUT_DIR="$WORK/quick" python3 -B exp-plot.py > "$WORK/plot.log" 2>&1; then
      tail -n 20 "$WORK/plot.log"
      fail "exp-plot.py fallo con los datos de QUICK=1 (arriba)"
   fi
   for fig in fig-mem fig-step fig-prune; do
      [ -s "$WORK/quick/$fig.pdf" ] || fail "exp-plot.py no dibujo $fig.pdf con los datos de QUICK=1"
   done
   res=(res-*.txt)
   if [ ${#res[@]} -gt 0 ]; then
      echo "== Corriendo exp-plot.py con los res-*.txt de la entrega"
      if ! DATA_DIR=. OUT_DIR="$WORK/figs" python3 -B exp-plot.py > "$WORK/plot2.log" 2>&1; then
         tail -n 20 "$WORK/plot2.log"
         fail "exp-plot.py fallo con los res-*.txt de la entrega (arriba)"
      fi
   fi
   tmp_after=$(find /tmp -maxdepth 1 -name 'ratmaze-exp.*' | wc -l)
   [ "$tmp_after" -le "$tmp_before" ] || fail "los scripts de experimentos dejaron temporales en /tmp"
fi
rm -f ratmaze.exe ratmaze-O0.exe
ls -A "$STAGE" | cmp -s - "$WORK/files.txt" || fail "las pruebas dejaron o borraron archivos en el directorio"
cd "$WORK" || fail "no se pudo entrar a $WORK"
echo "== Validando de nuevo"
validate "$STAGE" || fail "la entrega tiene archivos que no admite (arriba)"

# 4. Empaquetado y verificacion del .tgz
echo "== Empaquetando $NAME.tgz"
tar -czf "$NAME.tgz" "$NAME" || fail "tar -czf fallo"
tar -tzf "$NAME.tgz" > "$WORK/list.txt" || fail "tar -tzf fallo"
if grep -vxE "$NAME/|$NAME/[^/]+" "$WORK/list.txt"; then
   fail "el .tgz tiene entradas fuera de $NAME/ o en mas de un nivel (arriba)"
fi
[ "$(wc -l < "$WORK/list.txt")" -eq $(($(wc -l < "$WORK/files.txt") + 1)) ] || fail "el .tgz no tiene todos los archivos"
if tar -tvzf "$NAME.tgz" | awk -v d="$NAME/" '($6 == d && $1 != "drwxr-xr-x") || ($6 != d && $1 != "-rw-r--r--")' | grep .; then
   fail "el .tgz guarda permisos distintos de 644 (755 en el directorio)"
fi
mkdir "$WORK/check" && tar -xzf "$NAME.tgz" -C "$WORK/check" || fail "no se pudo extraer el .tgz"
diff -r "$STAGE" "$WORK/check/$NAME" > /dev/null || fail "el contenido del .tgz difiere del directorio probado"
mkdir -p "$ROOT/dist" && cp "$NAME.tgz" "$ROOT/dist/$NAME.tgz" || fail "no se pudo copiar el .tgz a dist/"
cmp -s "$NAME.tgz" "$ROOT/dist/$NAME.tgz" || fail "la copia de dist/$NAME.tgz difiere"

echo "== Contenido de dist/$NAME.tgz ($(stat -c %s "$NAME.tgz") bytes)"
sed "s|^|   |" "$WORK/list.txt"
if [ -n "$missing" ]; then
   echo "AVISO: todavia no es la entrega final; faltan los archivos de la fase final:$missing"
fi
echo "package_delivery.sh: dist/$NAME.tgz listo"
