#!/bin/bash
#
# exp-all.sh : corre todos los experimentos del articulo, uno tras otro
#
# Programmer: Maximiliano Correa Valdes
#             Juan Valdebenito Sanhueza
#
# Santiago de Chile, 16/12/2026
#
# Uso: bash exp-all.sh   (las variables de exp-lib.sh y de cada exp-*.sh)
# Corre exp-env.sh, exp-mem.sh, exp-stack.sh, exp-prune.sh, exp-step.sh y
# exp-time.sh, en ese orden, y termina con codigo 0 solo si todos
# terminan bien. Si uno falla, sigue con los demas; cada uno se puede
# volver a correr solo, y reescribe solo su res-*.txt. En total tarda unas
# 4 a 5 horas; con QUICK=1, unos pocos minutos.

DIR=$(dirname "$0")
FAILED=
START=$(date +%s)
for s in exp-env exp-mem exp-stack exp-prune exp-step exp-time; do
   echo "[$(date +%H:%M:%S)] === $s.sh ===" >&2
   t0=$(date +%s)
   bash "$DIR/$s.sh"
   rc=$?
   if [ "$rc" -ne 0 ]; then
      FAILED="$FAILED $s.sh"
      if [ "$rc" -eq 130 ]; then
         echo "exp-all.sh: interrumpido en $s.sh" >&2
         exit 130
      fi
   fi
   echo "[$(date +%H:%M:%S)] $s.sh: codigo $rc en $((($(date +%s) - t0) / 60)) min" >&2
done
echo "[$(date +%H:%M:%S)] total: $((($(date +%s) - START) / 60)) min" >&2
if [ -n "$FAILED" ]; then
   echo "exp-all.sh: fallaron$FAILED" >&2
   exit 1
fi
