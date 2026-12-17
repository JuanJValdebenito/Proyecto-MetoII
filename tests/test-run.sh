#!/bin/bash
#
# test-run.sh : suite funcional de ratmaze.exe
#
# Programmer: Maximiliano Correa Valdes
#             Juan Valdebenito Sanhueza
#
# Santiago de Chile, 7/12/2026
#
# Uso: bash test-run.sh
#    BIN_DIR    carpeta de ratmaze.exe y ratmaze-O0.exe (por defecto .)
#    DATA_DIR   carpeta de los archivos test-* (por defecto .)
#    RUN_SLOW   con 1, agrega las pruebas lentas (abajo)
# Corre las mismas pruebas con cada binario y termina con codigo 0 solo si
# todas pasan.
#
# Las pruebas se agrupan en cuatro fases, en el orden en que se desarrollo
# el programa:
# Fase 1: formato de archivo, -W (ida y vuelta), -GEN (familias 0 a 3 y
# semillas), codigos de salida, -VAL y falta de memoria (-MEM).
# Fase 2: -R2D con -P y -C (los .ans, OEIS A007764 y -VAL sobre su
# salida) y su pico de memoria exacto con -MEM.
# Fase 3: -R2C, -R1D, -ITP e -ITI (los .ans, la misma salida y los mismos
# contadores que -R2D en 207 laberintos, picos exactos y la serpentina de
# N = 2001 sin pila) y el formato de -T con los contadores de un oraculo
# independiente.
# Fase 4: -PR (los .ans, las rutas, los nodos y las celdas podadas de un
# oraculo independiente, la misma salida que -R2D en los 207 laberintos y
# nunca mas nodos que -ITI) y -NOSOLVE.
# Con RUN_SLOW=1, ademas (varios minutos y ~1 GiB de RAM libre): la grilla
# abierta de N = 7 en las cinco variantes de la Fase 3 y el limite de
# 1 GiB (los techos exactos de las seis variantes y el limite del SO).
# Los temporales van a /tmp y se borran al salir. Los bytes exactos de
# los mensajes OUT_OF_MEMORY suponen Linux x86_64 (struct Maze1D de 24 B)
# y las cantidades de rutas de -GEN kind 1, la rand() de glibc.

BIN_DIR=${BIN_DIR:-.}
DATA_DIR=${DATA_DIR:-.}
TMP=$(mktemp -d /tmp/ratmaze-test.XXXXXX) || exit 1
trap 'rm -rf "$TMP"' EXIT
NUL=/dev/null
PASS=0
FAIL=0

# run <stdin> <argumentos...>: salida en $TMP/out y $TMP/err, codigo en CODE
run() {
   local in=$1
   shift
   "$BIN" "$@" < "$in" > "$TMP/out" 2> "$TMP/err"
   CODE=$?
}

# pass_if <estado> <descripcion>: estado 0 es prueba correcta
pass_if() {
   if [ "$1" -eq 0 ]; then
      PASS=$((PASS + 1))
   else
      FAIL=$((FAIL + 1))
      echo "FALLA [$NAME] $2"
   fi
}

# expect_code <codigo> <stdin> <argumentos...>
expect_code() {
   local want=$1 in=$2
   shift 2
   run "$in" "$@"
   [ "$CODE" -eq "$want" ]
   pass_if $? "codigo $CODE (se esperaba $want): $*"
}

# expect_text <codigo> <stdin> <salida de una linea> <argumentos...>
expect_text() {
   local want=$1 in=$2 text=$3
   shift 3
   run "$in" "$@"
   [ "$CODE" -eq "$want" ] && [ "$(cat "$TMP/out")" = "$text" ]
   pass_if $? "codigo $CODE y salida '$(head -c 60 "$TMP/out")' (se esperaba $want y '$text'): $*"
}

# expect_file <codigo> <stdin> <archivo> <argumentos...>: stdout identico al archivo
expect_file() {
   local want=$1 in=$2 file=$3
   shift 3
   run "$in" "$@"
   [ "$CODE" -eq "$want" ] && cmp -s "$TMP/out" "$file"
   pass_if $? "codigo $CODE o salida distinta de $(basename "$file"): $*"
}

# count_open: celdas libres del laberinto que dejo -W en $TMP/out
count_open() {
   tail -n +2 "$TMP/out" | tr -cd 1 | wc -c
}

# snake_route <N>: ruta unica de la serpentina, derivada de su construccion
snake_route() {
   local n=$1 i route r l
   r=$(printf 'R%.0s' $(seq $((n - 1))))
   l=$(printf 'L%.0s' $(seq $((n - 1))))
   route=""
   for ((i = 0; i < (n + 1) / 2; i = i + 1)); do
      if [ $((i % 2)) -eq 0 ]; then
         route="$route$r"
      else
         route="$route$l"
      fi
      if [ "$i" -lt $(((n - 1) / 2)) ]; then
         route="${route}DD"
      fi
   done
   printf '%s\n' "$route"
}

fase1() {
   local f t k p kind n T1 T3B
   T1="$DATA_DIR/test-01-gfg-4x4.txt"
   T3B="$DATA_DIR/test-03b-single-wall-1x1.txt"

   # Ida y vuelta: los test-*.txt ya estan en el formato de -W
   for f in "$DATA_DIR"/test-*.txt; do
      expect_file 0 $NUL "$f" "$f" -W
      expect_file 0 "$f" "$f" - -W
   done
   for t in "1 1.0 1 0" "6 0.7 42 1" "21 0.593 7 1" "64 0 5 1" "64 1 5 1" "13 1.0 1 2" \
            "101 1.0 1 2" "15 1.0 1 3" "201 1.0 3 3"; do
      run $NUL -GEN $t -W
      pass_if $CODE "-GEN $t -W: codigo $CODE"
      cp "$TMP/out" "$TMP/gen.txt"
      expect_file 0 $NUL "$TMP/gen.txt" "$TMP/gen.txt" -W
   done
   sed 's/$/\r/' "$T1" > "$TMP/crlf.txt"
   expect_file 0 $NUL "$T1" "$TMP/crlf.txt" -W

   # Misma semilla, mismo laberinto; otra semilla, otro laberinto
   for t in "0.6 1" "1.0 3"; do
      read -r p kind <<< "$t"
      run $NUL -GEN 51 "$p" 7 "$kind" -W
      cp "$TMP/out" "$TMP/a.txt"
      run $NUL -GEN 51 "$p" 7 "$kind" -W
      cmp -s "$TMP/out" "$TMP/a.txt"
      pass_if $? "-GEN 51 $p 7 $kind: dos corridas con la misma semilla difieren"
      run $NUL -GEN 51 "$p" 8 "$kind" -W
      ! cmp -s "$TMP/out" "$TMP/a.txt"
      pass_if $? "-GEN 51 $p $kind: las semillas 7 y 8 dan el mismo laberinto"
   done

   # Familias: celdas libres esperadas por construccion
   run $NUL -GEN 64 0 5 1 -W
   [ "$(count_open)" -eq 2 ]
   pass_if $? "kind 1 con p = 0: deben quedar libres solo el inicio y el destino"
   run $NUL -GEN 64 1 5 1 -W
   [ "$(count_open)" -eq 4096 ]
   pass_if $? "kind 1 con p = 1: deben quedar libres las 64 x 64 celdas"
   run $NUL -GEN 101 1.0 1 2 -W
   [ "$(count_open)" -eq $((51 * 101 + 50)) ]
   pass_if $? "kind 2, N = 101: 51 filas llenas y una celda en cada una de las 50 filas impares"
   run $NUL -GEN 201 1.0 3 3 -W
   [ "$(count_open)" -eq $((2 * 101 * 101 - 1)) ]
   pass_if $? "kind 3, N = 201: 101^2 salas y una union por sala salvo la raiz"

   # Codigo 1: archivos invalidos
   printf '0\n' > "$TMP/bad-n0.txt"
   printf '65534\n' > "$TMP/bad-nbig.txt"
   printf -- '-3\n1 1 1\n1 1 1\n1 1 1\n' > "$TMP/bad-nneg.txt"
   printf '4x\n1 1 1 1\n' > "$TMP/bad-ngarbage.txt"
   printf '00000000000000000000000000000002\n1 1\n1 1\n' > "$TMP/bad-nlong.txt"
   printf '2\n1 2\n0 1\n' > "$TMP/bad-cell2.txt"
   printf '2\n1 01\n0 1\n' > "$TMP/bad-cell01.txt"
   printf '2\n1 4294967297\n0 1\n' > "$TMP/bad-cellbig.txt"
   printf '2\n1 -1\n0 1\n' > "$TMP/bad-cellneg.txt"
   printf '2\n1 0\n0\n' > "$TMP/bad-missing.txt"
   printf '2\n1 0\n0 1 1\n' > "$TMP/bad-extra.txt"
   printf '2\n1 0\n0 1\nfin\n' > "$TMP/bad-trailing.txt"
   : > "$TMP/bad-empty.txt"
   for f in "$TMP"/bad-*.txt "$TMP/no-existe.txt"; do
      expect_code 1 $NUL "$f" -W
   done
   expect_code 1 "$TMP/bad-cell2.txt" - -W

   # Codigo 1: argumentos
   expect_code 1 $NUL
   expect_code 1 $NUL "$T1"
   for t in "-5 1.0 1 0" "5x 1.0 1 0" "0 1.0 1 0" "65534 1.0 1 0" "99999999999999999999999 1.0 1 0" \
            "5 1.5 1 0" "5 -0.5 1 1" "5 +0.5 1 1" "5 0.5x 1 1" "5 nan 1 1" "5 0.5 -1 1" \
            "5 0.5 4294967296 1" "5 0.5 1 4" "5 0.5 1 -0" "7 1.0 1 2" "6 1.0 1 3"; do
      expect_code 1 $NUL -GEN $t -W
   done
   expect_code 1 $NUL -GEN 5 1.0 1 -W
   expect_code 1 $NUL "$T1" -X
   expect_code 1 $NUL "$T1" -W -MEM
   expect_code 1 $NUL "$T1" -W -MEM -1
   expect_code 1 $NUL "$T1" -W -MEM abc
   expect_code 1 $NUL "$T1" -W -MEM 1099511627777
   expect_code 1 $NUL "$T1" -W -NOSOLVE
   expect_code 1 $NUL "$T1" -W extra
   expect_code 1 $NUL "$T1" -R2D
   expect_code 1 $NUL "$T1" -R2D -X
   expect_code 1 "$T1" - -VAL
   expect_code 0 $NUL -GEN 5 1 4294967295 1 -W
   expect_code 0 $NUL -GEN 5 .5 0 1 -W
   expect_code 0 $NUL "$T1" -W -MEM 0
   expect_code 0 $NUL "$T1" -W -MEM 1099511627776

   # -VAL acepta las rutas de los test-*.ans, tambien con finales \r\n
   for f in "$DATA_DIR"/test-*.ans; do
      if grep -qx '[0-9][0-9]*' "$f"; then
         continue
      fi
      k=$(wc -l < "$f")
      k=$((k))
      expect_text 0 "$f" "valid=$k invalid=0 order=OK" "${f%.ans}.txt" -VAL
      sed 's/$/\r/' "$f" > "$TMP/crlf.ans"
      expect_text 0 "$TMP/crlf.ans" "valid=$k invalid=0 order=OK" "${f%.ans}.txt" -VAL
   done
   expect_text 0 "$DATA_DIR/test-05-snake-13x13.ans" "valid=1 invalid=0 order=OK" -GEN 13 1.0 1 2 -VAL
   n=101
   snake_route $n > "$TMP/snake.ans"
   [ "$(head -c -1 "$TMP/snake.ans" | wc -c)" -eq $(((n - 1) * (n + 3) / 2)) ]
   pass_if $? "la serpentina de N = 101 debe medir (N-1)(N+3)/2 pasos"
   expect_text 0 "$TMP/snake.ans" "valid=1 invalid=0 order=OK" -GEN $n 1.0 1 2 -VAL
   printf 'DDRDRR\nDRDDRR' > "$TMP/val.ans"
   expect_text 0 "$TMP/val.ans" "valid=2 invalid=0 order=OK" "$T1" -VAL

   # -VAL rechaza (codigo 3)
   for t in DDRDRL DDRDR DDRDRX RDDRDR DDUDRDRR DDRDRRL ""; do
      printf '%s\n' "$t" > "$TMP/val.ans"
      expect_text 3 "$TMP/val.ans" "valid=0 invalid=1 order=OK" "$T1" -VAL
   done
   printf 'DDRDRRDDRDRRDDRDR\n' > "$TMP/val.ans"
   expect_text 3 "$TMP/val.ans" "valid=0 invalid=1 order=OK" "$T1" -VAL
   printf 'DDRDRR\n%s\nDRDDRR\n' "$(printf 'D%.0s' $(seq 40))" > "$TMP/val.ans"
   expect_text 3 "$TMP/val.ans" "valid=2 invalid=1 order=OK" "$T1" -VAL
   printf 'DRDDRR\nDDRDRR\n' > "$TMP/val.ans"
   expect_text 3 "$TMP/val.ans" "valid=2 invalid=0 order=FAIL" "$T1" -VAL
   # La misma ruta dos veces: la segunda sigue siendo valida solo si
   # ValidatePath restauro el laberinto
   printf 'DDRDRR\nDDRDRR\n' > "$TMP/val.ans"
   expect_text 3 "$TMP/val.ans" "valid=2 invalid=0 order=FAIL" "$T1" -VAL
   printf '\n' > "$TMP/val.ans"
   expect_text 3 "$TMP/val.ans" "valid=0 invalid=1 order=OK" "$T3B" -VAL

   # Codigo 2: falta de memoria, sin llegar a llamar a calloc
   expect_code 2 $NUL -GEN 100 1.0 1 0 -W -MEM 1000
   grep -qx 'OUT_OF_MEMORY n=100 bytes=10404' "$TMP/err"
   pass_if $? "mensaje de -GEN 100 con -MEM 1000: $(head -c 60 "$TMP/err")"
   expect_code 2 $NUL "$T1" -W -MEM 59
   grep -qx 'OUT_OF_MEMORY n=4 bytes=36' "$TMP/err"
   pass_if $? "mensaje de test-01 con -MEM 59: $(head -c 60 "$TMP/err")"
   expect_code 0 $NUL "$T1" -W -MEM 60
   expect_code 2 "$DATA_DIR/test-01-gfg-4x4.ans" "$T1" -VAL -MEM 70
   expect_code 2 "$DATA_DIR/test-01-gfg-4x4.ans" "$T1" -VAL -MEM 78
   expect_code 0 "$DATA_DIR/test-01-gfg-4x4.ans" "$T1" -VAL -MEM 96
   expect_code 2 $NUL -GEN 65533 1.0 1 0 -W
   grep -qx 'OUT_OF_MEMORY n=65533 bytes=4294836225' "$TMP/err"
   pass_if $? "mensaje de -GEN 65533: $(head -c 60 "$TMP/err")"
}

# paths_val <k> <argumentos del laberinto...>: -R2D -P da k lineas y -VAL
# las acepta todas, en orden estrictamente creciente
paths_val() {
   local k=$1
   shift
   run $NUL "$@" -R2D -P
   cp "$TMP/out" "$TMP/paths.txt"
   [ "$CODE" -eq 0 ] && [ "$(wc -l < "$TMP/paths.txt")" -eq "$k" ]
   pass_if $? "codigo $CODE y $(wc -l < "$TMP/paths.txt") rutas (se esperaban $k): $* -R2D -P"
   expect_text 0 "$TMP/paths.txt" "valid=$k invalid=0 order=OK" "$@" -VAL
}

fase2() {
   local f t k n v want T1
   T1="$DATA_DIR/test-01-gfg-4x4.txt"

   # Los test-*.ans: rutas en -P o cantidad en -C; -VAL acepta -P
   for f in "$DATA_DIR"/test-*.ans; do
      t="${f%.ans}.txt"
      if grep -qx '[0-9][0-9]*' "$f"; then
         expect_file 0 $NUL "$f" "$t" -R2D -C
         k=$(cat "$f")
      else
         expect_file 0 $NUL "$f" "$t" -R2D -P
         k=$(wc -l < "$f")
         k=$((k))
         expect_text 0 $NUL "$k" "$t" -R2D -C
      fi
      paths_val "$k" "$t"
   done
   expect_file 0 "$T1" "$DATA_DIR/test-01-gfg-4x4.ans" - -R2D -P

   # Grilla abierta, N = 1..6: OEIS A007764
   n=1
   for k in 1 2 12 184 8512 1262816; do
      expect_text 0 $NUL "$k" -GEN $n 1.0 1 0 -R2D -C
      paths_val "$k" -GEN $n 1.0 1 0
      n=$((n + 1))
   done

   # Serpentina y perfecto (ruta unica) y percolacion, con las cantidades
   # de un oraculo independiente (vuelta atras en Python)
   snake_route 101 > "$TMP/snake.ans"
   expect_file 0 $NUL "$TMP/snake.ans" -GEN 101 1.0 1 2 -R2D -P
   expect_text 0 $NUL 1 -GEN 201 1.0 3 3 -R2D -C
   paths_val 1 -GEN 201 1.0 3 3
   for t in "6 0.7 42 16" "6 0.6 5 0" "7 0.6 3 648" "7 0.7 9 2" "8 0.65 11 180"; do
      read -r n v f k <<< "$t"
      expect_text 0 $NUL "$k" -GEN "$n" "$v" "$f" 1 -R2D -C
      paths_val "$k" -GEN "$n" "$v" "$f" 1
   done

   # Inicio o destino bloqueados: lista vacia
   printf '2\n0 1\n1 1\n' > "$TMP/start0.txt"
   printf '2\n1 1\n1 0\n' > "$TMP/dest0.txt"
   for f in "$TMP/start0.txt" "$TMP/dest0.txt"; do
      expect_text 0 $NUL 0 "$f" -R2D -C
      expect_file 0 $NUL $NUL "$f" -R2D -P
   done

   # Pico de -R2D: 8N^2 + 16N + 24 B, mas N^2 de la ruta en -P. Con el
   # pico exacto termina; con un byte menos, codigo 2 y el pedido exacto
   expect_text 0 $NUL 2 "$T1" -R2D -C -MEM 216
   expect_code 2 $NUL "$T1" -R2D -C -MEM 215
   grep -qx 'OUT_OF_MEMORY n=4 bytes=16' "$TMP/err"
   pass_if $? "mensaje de test-01 -R2D -C con -MEM 215: $(head -c 60 "$TMP/err")"
   expect_code 2 $NUL "$T1" -R2D -C -MEM 100
   grep -qx 'OUT_OF_MEMORY n=4 bytes=32' "$TMP/err"
   pass_if $? "mensaje de test-01 -R2D -C con -MEM 100: $(head -c 60 "$TMP/err")"
   expect_file 0 $NUL "$DATA_DIR/test-01-gfg-4x4.ans" "$T1" -R2D -P -MEM 232
   k=0
   for ((v = 1; v < 232; v = v + 1)); do
      run $NUL "$T1" -R2D -P -MEM $v
      if [ "$CODE" -ne 2 ] || [ -s "$TMP/out" ]; then
         k=$((k + 1))
      fi
   done
   [ "$k" -eq 0 ]
   pass_if $? "test-01 -R2D -P con -MEM de 1 a 231: $k corridas sin codigo 2 o con salida"
   expect_code 0 $NUL "$T1" -R2D -P -MEM 0
   n=101
   want=$((8 * n * n + 16 * n + 24))
   expect_text 0 $NUL 1 -GEN $n 1.0 1 3 -R2D -C -MEM $want
   expect_code 2 $NUL -GEN $n 1.0 1 3 -R2D -C -MEM $((want - 1))
   grep -qx "OUT_OF_MEMORY n=$n bytes=$((4 * n))" "$TMP/err"
   pass_if $? "mensaje de -GEN $n -R2D -C con -MEM $((want - 1)): $(head -c 60 "$TMP/err")"
   run $NUL -GEN $n 1.0 1 3 -R2D -P -MEM $((want + n * n))
   [ "$CODE" -eq 0 ] && [ "$(wc -l < "$TMP/out")" -eq 1 ]
   pass_if $? "codigo $CODE: -GEN $n -R2D -P con -MEM $((want + n * n))"
   expect_code 2 $NUL -GEN $n 1.0 1 3 -R2D -P -MEM $((want + n * n - 1))
   grep -qx "OUT_OF_MEMORY n=$n bytes=$((n * n))" "$TMP/err"
   pass_if $? "mensaje de -GEN $n -R2D -P con -MEM $((want + n * n - 1)): $(head -c 60 "$TMP/err")"
}

# tline <argumentos...>: corre con stdin vacio y deja la salida -T en el
# arreglo TF (TF[0] = n ... TF[9] = wall_s). TOK = 0 si termino con
# codigo 0 y escribio una sola linea de 10 campos con el formato de cada uno
tline() {
   local i
   run $NUL "$@"
   TOK=1
   TF=()
   if [ "$CODE" -eq 0 ] && [ "$(wc -l < "$TMP/out")" -eq 1 ]; then
      read -r -a TF < "$TMP/out"
      TOK=0
      [ "${#TF[@]}" -eq 10 ] || TOK=1
      for i in 0 2 3 4 5 6 7; do
         [[ ${TF[$i]} =~ ^[0-9]+$ ]] || TOK=1
      done
      [[ ${TF[1]} =~ ^-[A-Z0-9]+$ ]] || TOK=1
      [[ ${TF[8]} =~ ^[0-9]+\.[0-9]{6}$ ]] || TOK=1
      [[ ${TF[9]} =~ ^[0-9]+\.[0-9]{6}$ ]] || TOK=1
   fi
}

# peak <variante> <N>: mem_peak en -C y -T (sin la ruta de -P). -R2D: el
# mayor entre la copia (Maze1D + Maze2D con grid) y el final (grid + vis)
peak() {
   local n=$2 a b
   case $1 in
      -R2D)
         a=$((48 + (n + 2) * (n + 2) + 8 * n + 4 * n * n))
         b=$((24 + 16 * n + 8 * n * n))
         if [ "$a" -gt "$b" ]; then echo "$a"; else echo "$b"; fi ;;
      -R2C) echo $((24 + (n + 2) * (n + 2) + 8 * n)) ;;
      -ITP) echo $((40 + (n + 2) * (n + 2) + n * n)) ;;
      *) echo $((24 + (n + 2) * (n + 2))) ;;
   esac
}

# run_lim <opcion de ulimit> <valor> <stdin> <argumentos...>: como run, con
# un limite solo para ese proceso (-s 8192: pila de 8 MiB; -v 1048576:
# 1 GiB de memoria virtual)
run_lim() {
   local opt=$1 val=$2 in=$3
   shift 3
   ( ulimit -S "$opt" "$val" && exec "$BIN" "$@" ) < "$in" > "$TMP/out" 2> "$TMP/err"
   CODE=$?
}

# maze_list: deja en $TMP/mazes.txt los argumentos de -GEN de 207
# laberintos: 200 de kind 1 con N de 2 a 6 (p de 0.6 a 0.9, 40 semillas) y
# los 7 kind 2 y kind 3 validos con N <= 6
maze_list() {
   local s n
   : > "$TMP/mazes.txt"
   for ((s = 1; s <= 40; s = s + 1)); do
      for n in 2 3 4 5 6; do
         echo "$n 0.$((6 + s % 4)) $s 1" >> "$TMP/mazes.txt"
      done
   done
   printf '%s\n' "1 1.0 1 2" "5 1.0 1 2" "1 1.0 1 3" "3 1.0 1 3" "5 1.0 1 3" "5 1.0 2 3" "5 1.0 3 3" >> "$TMP/mazes.txt"
}

fase3() {
   local f t k n v ref want nodes dead total T1 NEW
   local -A badp badt
   T1="$DATA_DIR/test-01-gfg-4x4.txt"
   NEW="-R2C -R1D -ITP -ITI"

   # Los test-*.ans con las cuatro variantes de la Fase 3
   for f in "$DATA_DIR"/test-*.ans; do
      t="${f%.ans}.txt"
      for v in $NEW; do
         if grep -qx '[0-9][0-9]*' "$f"; then
            expect_file 0 $NUL "$f" "$t" $v -C
         else
            expect_file 0 $NUL "$f" "$t" $v -P
         fi
      done
   done

   # -T: formato y contadores del oraculo independiente en Python (rutas,
   # nodos visitados y callejones), iguales en las cinco
   # variantes, y el pico exacto de cada una
   for t in "test-01-gfg-4x4 2 14 2" "test-02-gfg-nopath-2x2 0 1 1" "test-03a-single-open-1x1 1 1 0" \
            "test-03b-single-wall-1x1 0 0 0" "test-04-open-5x5 8512 90111 17716" "test-05-snake-13x13 1 97 0" \
            "test-06-deadends-8x8 2 56 11" "test-07-perfect-15x15 1 127 15" "test-08-disconnected-8x8 0 153745 40440"; do
      read -r f k nodes dead <<< "$t"
      n=$(head -n 1 "$DATA_DIR/$f.txt")
      for v in -R2D $NEW; do
         want="$n $v $k $nodes $dead 0 $(peak $v "$n")"
         tline "$DATA_DIR/$f.txt" $v -T
         [ "$TOK" -eq 0 ] && [ "${TF[*]:0:7}" = "$want" ]
         pass_if $? "-T de $f: '$(head -c 70 "$TMP/out")' (se esperaba '$want ...')"
      done
   done

   # Inicio o destino bloqueados: lista vacia sin visitar nodos
   printf '2\n0 1\n1 1\n' > "$TMP/start0.txt"
   printf '2\n1 1\n1 0\n' > "$TMP/dest0.txt"
   for f in "$TMP/start0.txt" "$TMP/dest0.txt"; do
      for v in $NEW; do
         expect_file 0 $NUL $NUL "$f" $v -P
         tline "$f" $v -T
         [ "$TOK" -eq 0 ] && [ "${TF[*]:2:3}" = "0 0 0" ]
         pass_if $? "-T de $(basename "$f") $v: '$(head -c 70 "$TMP/out")'"
      done
   done

   # Misma salida -P y mismos contadores que -R2D en los 207 laberintos de
   # maze_list
   maze_list
   for v in $NEW; do
      badp[$v]=0
      badt[$v]=0
   done
   total=0
   while read -r t; do
      total=$((total + 1))
      run $NUL -GEN $t -R2D -P
      cp "$TMP/out" "$TMP/ref.txt"
      tline -GEN $t -R2D -T
      ref="${TF[*]:2:3}"
      for v in $NEW; do
         run $NUL -GEN $t $v -P
         if [ "$CODE" -ne 0 ] || ! cmp -s "$TMP/out" "$TMP/ref.txt"; then
            badp[$v]=$((badp[$v] + 1))
            echo "   difiere -P: -GEN $t $v"
         fi
         tline -GEN $t $v -T
         if [ "$TOK" -ne 0 ] || [ "${TF[*]:2:3}" != "$ref" ]; then
            badt[$v]=$((badt[$v] + 1))
            echo "   difiere -T: -GEN $t $v: '$(head -c 90 "$TMP/out")' frente a '$ref'"
         fi
      done
   done < "$TMP/mazes.txt"
   for v in $NEW; do
      [ "${badp[$v]}" -eq 0 ]
      pass_if $? "$v: salida -P distinta de -R2D en ${badp[$v]} de $total laberintos"
      [ "${badt[$v]}" -eq 0 ]
      pass_if $? "$v: contadores distintos de -R2D en ${badt[$v]} de $total laberintos"
   done

   # Grilla abierta, N = 1..6: rutas de OEIS A007764 y los mismos nodos y
   # callejones que -R2D
   n=1
   for k in 1 2 12 184 8512 1262816; do
      tline -GEN $n 1.0 1 0 -R2D -T
      ref="${TF[*]:2:3}"
      for v in $NEW; do
         tline -GEN $n 1.0 1 0 $v -T
         [ "$TOK" -eq 0 ] && [ "${TF[2]}" -eq "$k" ] && [ "${TF[*]:2:3}" = "$ref" ]
         pass_if $? "-GEN $n 1.0 1 0 $v -T: '$(head -c 90 "$TMP/out")' (se esperaba $k rutas y '$ref')"
      done
      n=$((n + 1))
   done

   # -ITP e -ITI no usan la pila del sistema: completan la serpentina de
   # N = 2001, cuya ruta unica mide 2 004 000 pasos, y -VAL la acepta
   for v in -ITP -ITI; do
      tline -GEN 2001 1.0 1 2 $v -T
      [ "$TOK" -eq 0 ] && [ "${TF[*]:2:3}" = "1 2004001 0" ]
      pass_if $? "-GEN 2001 1.0 1 2 $v -T: '$(head -c 70 "$TMP/out")'"
      run $NUL -GEN 2001 1.0 1 2 $v -P
      cp "$TMP/out" "$TMP/paths.txt"
      expect_text 0 "$TMP/paths.txt" "valid=1 invalid=0 order=OK" -GEN 2001 1.0 1 2 -VAL
   done

   # Picos exactos en test-01: con el pico completa; con un byte menos,
   # codigo 2 y el pedido que falla (-C: punteros de fila en -R2C, celdas
   # en -R1D e -ITI, direcciones de la pila en -ITP; -P: la ruta, N^2 = 16)
   for t in "-R2C 32" "-R1D 36" "-ITP 16" "-ITI 36"; do
      read -r v k <<< "$t"
      want=$(peak $v 4)
      expect_text 0 $NUL 2 "$T1" $v -C -MEM $want
      expect_code 2 $NUL "$T1" $v -C -MEM $((want - 1))
      grep -qx "OUT_OF_MEMORY n=4 bytes=$k" "$TMP/err"
      pass_if $? "mensaje de test-01 $v -C con -MEM $((want - 1)): $(head -c 60 "$TMP/err")"
      expect_file 0 $NUL "$DATA_DIR/test-01-gfg-4x4.ans" "$T1" $v -P -MEM $((want + 16))
      expect_code 2 $NUL "$T1" $v -P -MEM $((want + 15))
      grep -qx 'OUT_OF_MEMORY n=4 bytes=16' "$TMP/err"
      pass_if $? "mensaje de test-01 $v -P con -MEM $((want + 15)): $(head -c 60 "$TMP/err")"
   done

   # RUN_SLOW=1: grilla abierta de N = 7, 575 780 564 rutas en las cinco variantes
   if [ "${RUN_SLOW:-0}" = 1 ]; then
      tline -GEN 7 1.0 1 0 -R2D -T
      ref="${TF[*]:2:3}"
      [ "$TOK" -eq 0 ] && [ "${TF[2]}" -eq 575780564 ]
      pass_if $? "-GEN 7 1.0 1 0 -R2D -T: '$(head -c 70 "$TMP/out")'"
      for v in $NEW; do
         tline -GEN 7 1.0 1 0 $v -T
         [ "$TOK" -eq 0 ] && [ "${TF[*]:2:3}" = "$ref" ]
         pass_if $? "-GEN 7 1.0 1 0 $v -T: '$(head -c 90 "$TMP/out")' (se esperaba '$ref')"
      done
   fi
}

fase4() {
   local f t k n v want nodes dead pr total badp badt T1
   T1="$DATA_DIR/test-01-gfg-4x4.txt"

   # Los test-*.ans con -PR
   for f in "$DATA_DIR"/test-*.ans; do
      t="${f%.ans}.txt"
      if grep -qx '[0-9][0-9]*' "$f"; then
         expect_file 0 $NUL "$f" "$t" -PR -C
      else
         expect_file 0 $NUL "$f" "$t" -PR -P
      fi
   done

   # -T de -PR: rutas, nodos, callejones y celdas podadas de un oraculo
   # independiente en Python (BFS desde el destino y luego quitar celdas de
   # grado <= 1 hasta un punto fijo), con el pico de -ITI. Visita menos
   # nodos que las demas variantes en test-06 (34 frente a 56) y ninguno en
   # test-08 (frente a 153 745)
   for t in "test-01-gfg-4x4 2 14 2 1" "test-02-gfg-nopath-2x2 0 0 0 1" "test-03a-single-open-1x1 1 1 0 0" \
            "test-03b-single-wall-1x1 0 0 0 0" "test-04-open-5x5 8512 90111 17716 0" "test-05-snake-13x13 1 97 0 0" \
            "test-06-deadends-8x8 2 34 2 12" "test-07-perfect-15x15 1 29 0 98" "test-08-disconnected-8x8 0 0 0 25"; do
      read -r f k nodes dead pr <<< "$t"
      n=$(head -n 1 "$DATA_DIR/$f.txt")
      want="$n -PR $k $nodes $dead $pr $(peak -ITI "$n")"
      tline "$DATA_DIR/$f.txt" -PR -T
      [ "$TOK" -eq 0 ] && [ "${TF[*]:0:7}" = "$want" ]
      pass_if $? "-T de $f: '$(head -c 70 "$TMP/out")' (se esperaba '$want ...')"
   done

   # Inicio o destino bloqueados: lista vacia en O(1), sin nodos ni poda
   printf '2\n0 1\n1 1\n' > "$TMP/start0.txt"
   printf '2\n1 1\n1 0\n' > "$TMP/dest0.txt"
   for f in "$TMP/start0.txt" "$TMP/dest0.txt"; do
      expect_file 0 $NUL $NUL "$f" -PR -P
      tline "$f" -PR -T
      [ "$TOK" -eq 0 ] && [ "${TF[*]:2:4}" = "0 0 0 0" ]
      pass_if $? "-T de $(basename "$f") -PR: '$(head -c 70 "$TMP/out")'"
   done

   # En los 207 laberintos de maze_list: la misma salida -P que -R2D, y las
   # mismas rutas que -ITI con a lo sumo sus nodos (la poda solo quita
   # celdas que ninguna ruta usa)
   maze_list
   badp=0
   badt=0
   total=0
   while read -r t; do
      total=$((total + 1))
      run $NUL -GEN $t -R2D -P
      cp "$TMP/out" "$TMP/ref.txt"
      run $NUL -GEN $t -PR -P
      if [ "$CODE" -ne 0 ] || ! cmp -s "$TMP/out" "$TMP/ref.txt"; then
         badp=$((badp + 1))
         echo "   difiere -P: -GEN $t -PR"
      fi
      tline -GEN $t -ITI -T
      k=${TF[2]}
      nodes=${TF[3]}
      tline -GEN $t -PR -T
      if [ "$TOK" -ne 0 ] || [ "${TF[2]}" != "$k" ] || [ "${TF[3]}" -gt "$nodes" ]; then
         badt=$((badt + 1))
         echo "   difiere -T: -GEN $t -PR: '$(head -c 90 "$TMP/out")' frente a $k rutas y $nodes nodos de -ITI"
      fi
   done < "$TMP/mazes.txt"
   [ "$badp" -eq 0 ]
   pass_if $? "-PR: salida -P distinta de -R2D en $badp de $total laberintos"
   [ "$badt" -eq 0 ]
   pass_if $? "-PR: rutas distintas de las de -ITI o mas nodos en $badt de $total laberintos"

   # Perfecto: la poda deja solo la ruta unica (2N - 1 celdas) y quita las
   # otras (N - 1)^2 / 2; la serpentina no tiene nada que podar
   tline -GEN 201 1.0 1 3 -PR -T
   [ "$TOK" -eq 0 ] && [ "${TF[*]:2:4}" = "1 401 0 20000" ]
   pass_if $? "-GEN 201 1.0 1 3 -PR -T: '$(head -c 70 "$TMP/out")'"
   tline -GEN 2001 1.0 1 2 -PR -T
   [ "$TOK" -eq 0 ] && [ "${TF[*]:2:4}" = "1 2004001 0 0" ]
   pass_if $? "-GEN 2001 1.0 1 2 -PR -T: '$(head -c 70 "$TMP/out")'"

   # -NOSOLVE: reserva lo mismo que la corrida completa (el mismo pico, y en
   # -P tambien la ruta) pero no busca: contadores en 0 y ninguna ruta
   for v in -R2D -R2C -R1D -ITP -ITI -PR; do
      want="4 $v 0 0 0 0 $(peak $v 4)"
      tline "$T1" $v -T -NOSOLVE
      [ "$TOK" -eq 0 ] && [ "${TF[*]:0:7}" = "$want" ]
      pass_if $? "-T -NOSOLVE de test-01 $v: '$(head -c 70 "$TMP/out")' (se esperaba '$want ...')"
   done
   expect_text 0 $NUL 0 "$T1" -ITI -C -NOSOLVE
   want=$(peak -ITI 4)
   expect_file 0 $NUL $NUL "$T1" -ITI -P -NOSOLVE -MEM $((want + 16))
   expect_code 2 $NUL "$T1" -ITI -P -NOSOLVE -MEM $((want + 15))

   # Picos exactos de -PR en test-01, los de -ITI: con el pico completa; con
   # un byte menos, codigo 2 por las celdas (-C) o por la ruta (-P)
   expect_text 0 $NUL 2 "$T1" -PR -C -MEM $want
   expect_code 2 $NUL "$T1" -PR -C -MEM $((want - 1))
   grep -qx 'OUT_OF_MEMORY n=4 bytes=36' "$TMP/err"
   pass_if $? "mensaje de test-01 -PR -C con -MEM $((want - 1)): $(head -c 60 "$TMP/err")"
   expect_file 0 $NUL "$DATA_DIR/test-01-gfg-4x4.ans" "$T1" -PR -P -MEM $((want + 16))
   expect_code 2 $NUL "$T1" -PR -P -MEM $((want + 15))
   grep -qx 'OUT_OF_MEMORY n=4 bytes=16' "$TMP/err"
   pass_if $? "mensaje de test-01 -PR -P con -MEM $((want + 15)): $(head -c 60 "$TMP/err")"

   # Techo de -ITI, -R1D y -PR con el control interno: con N = 32 767, el
   # primer N impar que no entra, la Maze1D pide 32 769^2 B y se rechaza sin
   # reservar
   for v in -ITI -R1D -PR; do
      expect_code 2 $NUL -GEN 32767 1.0 1 3 $v -C
      grep -qx 'OUT_OF_MEMORY n=32767 bytes=1073807361' "$TMP/err"
      pass_if $? "mensaje de -GEN 32767 1.0 1 3 $v -C: $(head -c 60 "$TMP/err")"
   done

   # RUN_SLOW=1: el limite de 1 GiB. En kind 3, el mayor N impar de cada
   # variante completa con la pila del sistema en 8 MiB (la profundidad
   # llega a 2(N - 1)), y el siguiente termina con codigo 2 por el pedido que
   # ya no entra: la Maze1D, los punteros de fila (-R2C), las direcciones de
   # la pila (-ITP) o una fila de vis (-R2D). Con 1 GiB de memoria virtual
   # y sin control interno, N = 33 001 termina con codigo 2 por calloc == NULL
   if [ "${RUN_SLOW:-0}" = 1 ]; then
      for t in "-ITI 32765 1073807361" "-R1D 32765 1073807361" "-PR 32765 1073807361" \
               "-R2C 32761 262104" "-ITP 23169 536895241" "-R2D 11583 46340"; do
         read -r v n k <<< "$t"
         run_lim -s 8192 $NUL -GEN $n 1.0 1 3 $v -C
         [ "$CODE" -eq 0 ] && [ "$(cat "$TMP/out")" = 1 ]
         pass_if $? "-GEN $n 1.0 1 3 $v -C con ulimit -s 8192: codigo $CODE, salida '$(head -c 20 "$TMP/out")'"
         expect_code 2 $NUL -GEN $((n + 2)) 1.0 1 3 $v -C
         grep -qx "OUT_OF_MEMORY n=$((n + 2)) bytes=$k" "$TMP/err"
         pass_if $? "mensaje de -GEN $((n + 2)) 1.0 1 3 $v -C: $(head -c 60 "$TMP/err")"
      done
      run_lim -v 1048576 $NUL -GEN 33001 1.0 1 3 -ITI -T -MEM 0
      [ "$CODE" -eq 2 ] && grep -qx 'OUT_OF_MEMORY n=33001 bytes=1089198009' "$TMP/err"
      pass_if $? "-GEN 33001 1.0 1 3 -ITI -T -MEM 0 con ulimit -v 1048576: codigo $CODE, $(head -c 60 "$TMP/err")"
   fi
}

for NAME in ratmaze.exe ratmaze-O0.exe; do
   BIN="$BIN_DIR/$NAME"
   if [ ! -x "$BIN" ]; then
      echo "AVISO: no se encontro $BIN (se omite)"
      continue
   fi
   fase1
   fase2
   fase3
   fase4
done
echo "test-run.sh: $PASS pruebas correctas y $FAIL fallidas"
[ "$FAIL" -eq 0 ] && [ "$PASS" -gt 0 ]
