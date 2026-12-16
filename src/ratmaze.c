/*****************************************************
 *
 * ratmaze.c : Rat in a Maze (todas las rutas): seis
 *             variantes, generador de laberintos y
 *             validador de rutas
 *
 * Programmer: Maximiliano Correa Valdes
 *             Juan Valdebenito Sanhueza
 *
 * Santiago de Chile, 7/12/2026
 *
 ****************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
#include "mazesolve.h"


/*
 *
 */
void Usage(char *mess) {

   fprintf(stderr,"\nUsage: %s <archivo|-> <variante> <-P|-C|-T> [opciones]\n",mess);
   fprintf(stderr,"       %s -GEN <N> <p> <semilla> <kind> <variante> <-P|-C|-T> [opciones]\n",mess);
   fprintf(stderr,"       %s <archivo|-> -W [-MEM <bytes>]\n",mess);
   fprintf(stderr,"       %s -GEN <N> <p> <semilla> <kind> -W [-MEM <bytes>]\n",mess);
   fprintf(stderr,"       %s <archivo> -VAL [-MEM <bytes>]    (rutas por stdin)\n",mess);
   fprintf(stderr,"       %s -GEN <N> <p> <semilla> <kind> -VAL [-MEM <bytes>]\n",mess);
   fprintf(stderr,"\n variante in {-R2D, -R2C, -R1D, -ITP, -ITI, -PR}\n");
   fprintf(stderr," salida in {-P (rutas), -C (cantidad), -T (linea tabular)}\n");
   fprintf(stderr," kind in {0 (abierta), 1 (percolacion, p en [0,1]), 2 (serpentina, N = 1 mod 4),");
   fprintf(stderr," 3 (perfecto, N impar)}\n");
   fprintf(stderr," opciones: -MEM <bytes> (0 = sin control interno; por defecto 2^30), -NOSOLVE\n");
   fprintf(stderr," codigos: 0 ok, 1 argumentos o formato, 2 sin memoria, 3 -VAL fallido\n\n");
}


/*
 *
 */
unsigned char IsVariant(char *s) {

   if (strcmp(s,"-R2D") == 0 || strcmp(s,"-R2C") == 0 || strcmp(s,"-R1D") == 0)
      return TRUE;
   if (strcmp(s,"-ITP") == 0 || strcmp(s,"-ITI") == 0 || strcmp(s,"-PR") == 0)
      return TRUE;
   return FALSE;
}


/*
 *
 */
unsigned char ParseMode(char *s, unsigned char *mode) {

   if (strcmp(s,"-P") == 0) {
      *mode = OUT_PRINT;
      return TRUE;
   }
   if (strcmp(s,"-C") == 0) {
      *mode = OUT_COUNT;
      return TRUE;
   }
   if (strcmp(s,"-T") == 0) {
      *mode = OUT_TIME;
      return TRUE;
   }
   return FALSE;
}


/*
 * -GEN <N> <p> <semilla> <kind>: devuelve NULL o el motivo del error
 */
char *ParseGen(char *argv[], struct CmdArgs *ca) {

   unsigned long v;

   v = 0;
   if (ParseUnsigned(argv[2],N_LIMIT,&v) == FALSE || v == 0)
      return "N debe ser un entero entre 1 y 65533";
   ca->n = v;
   if (ParseFloat(argv[3],&ca->p) == FALSE || ca->p > 1)
      return "p debe ser un real en [0, 1]";
   if (ParseUnsigned(argv[4],SEED_LIMIT,&v) == FALSE)
      return "la semilla debe ser un entero entre 0 y 4294967295";
   ca->seed = v;
   if (ParseUnsigned(argv[5],KIND_PERFECT,&v) == FALSE)
      return "kind debe ser 0, 1, 2 o 3";
   ca->kind = v;
   if (ca->kind == KIND_SNAKE && ca->n % 4 != 1)
      return "kind 2 (serpentina) exige N = 1 (mod 4)";
   if (ca->kind == KIND_PERFECT && ca->n % 2 == 0)
      return "kind 3 (perfecto) exige N impar";
   return NULL;
}


/*
 * Valida toda la linea de comandos antes de reservar memoria: devuelve
 * NULL o el motivo del error (codigo EXIT_ARGS)
 */
char *ParseArgs(int argc, char *argv[], struct CmdArgs *ca) {

   unsigned long v;
   char *err;
   int a;

   ca->source = NULL;
   ca->action = NULL;
   ca->n = 0;
   ca->p = 0;
   ca->seed = 0;
   ca->kind = KIND_OPEN;
   ca->out_mode = OUT_COUNT;
   ca->nosolve = FALSE;
   ca->mem_limit = MEM_LIMIT_DEFAULT;
   v = 0;
   if (argc < 3)
      return "faltan argumentos";
   if (strcmp(argv[1],"-GEN") == 0) {
      if (argc < 7)
         return "-GEN necesita N, p, semilla y kind";
      err = ParseGen(argv,ca);
      if (err != NULL)
         return err;
      a = 6;
   }
   else {
      ca->source = argv[1];
      a = 2;
   }
   if (a >= argc)
      return "falta la accion: -W, -VAL o una variante";
   ca->action = argv[a];
   a = a + 1;
   if (IsVariant(ca->action) == FALSE && strcmp(ca->action,"-W") != 0 && strcmp(ca->action,"-VAL") != 0)
      return "accion desconocida: se espera -W, -VAL o una variante";
   if (IsVariant(ca->action) == TRUE) {
      if (a >= argc || ParseMode(argv[a],&ca->out_mode) == FALSE)
         return "falta el modo de salida: -P, -C o -T";
      a = a + 1;
   }
   while (a < argc) {
      if (strcmp(argv[a],"-NOSOLVE") == 0 && IsVariant(ca->action) == TRUE) {
         ca->nosolve = TRUE;
         a = a + 1;
      }
      else {
         if (strcmp(argv[a],"-MEM") != 0 || a + 1 >= argc || ParseUnsigned(argv[a + 1],MEM_LIMIT_MAX,&v) == FALSE)
            return "opcion invalida: -MEM <bytes> o -NOSOLVE (este, solo con una variante)";
         ca->mem_limit = v;
         a = a + 2;
      }
   }
   if (ca->source != NULL && strcmp(ca->source,"-") == 0 && strcmp(ca->action,"-VAL") == 0)
      return "- -VAL: el laberinto y las rutas no pueden llegar ambos por stdin";
   return NULL;
}


/*
 * Lee el laberinto del archivo, de stdin ("-") o lo genera (-GEN).
 * NULL con mb->failed != 0 es falta de memoria; si no, error de formato
 */
struct Maze1D *LoadMaze(struct CmdArgs *ca, struct MemBudget *mb) {

   struct Maze1D *m;
   FILE *fp;

   if (ca->source == NULL) {
      m = GenerateMaze1D(ca->n,ca->p,ca->seed,ca->kind,mb);
      if (m == NULL)
         PrintNoMem(ca->n,mb);
      return m;
   }
   if (strcmp(ca->source,"-") == 0)
      return ReadMaze1D(stdin,mb);
   fp = fopen(ca->source,"r");
   if (fp == NULL) {
      fprintf(stderr,"ratmaze: no se puede abrir %s\n",ca->source);
      return NULL;
   }
   m = ReadMaze1D(fp,mb);
   fclose(fp);
   return m;
}


/*
 * Lee una linea de fp sin el '\n' ni un '\r' final. buf (de max + 2
 * bytes) guarda a lo sumo max + 1 caracteres; si la linea tiene mas de
 * max, *len queda mayor que max y buf no sirve. FALSE al final de fp
 */
unsigned char ReadLine(FILE *fp, char *buf, unsigned long max, unsigned long *len) {

   unsigned long k;
   int ch;

   ch = getc(fp);
   if (ch == EOF)
      return FALSE;
   k = 0;
   while (ch != EOF && ch != '\n') {
      if (k <= max)
         buf[k] = ch;
      k = k + 1;
      ch = getc(fp);
   }
   if (k > 0 && k <= max + 1 && buf[k - 1] == '\r')
      k = k - 1;
   if (k <= max)
      buf[k] = '\0';
   *len = k;
   return TRUE;
}


/*
 * -VAL: lee rutas de fp, una por linea, en buffers de N * N + 2 bytes.
 * Una linea de mas de N * N caracteres es invalida y no entra en la
 * comparacion de orden; las demas pasan por ValidatePath y deben venir
 * en orden estrictamente creciente (strcmp)
 */
int ValidateStream(struct Maze1D *m, FILE *fp, struct MemBudget *mb) {

   unsigned long max, cap, len, valid, invalid;
   unsigned char order, first;
   char *cur, *prev, *tmp;

   max = m->n;
   max = max * m->n;
   cap = max + 2;
   cur = BudgetCalloc(mb,cap,1);
   if (cur == NULL) {
      PrintNoMem(m->n,mb);
      return EXIT_NOMEM;
   }
   prev = BudgetCalloc(mb,cap,1);
   if (prev == NULL) {
      BudgetFree(mb,cur,cap);
      PrintNoMem(m->n,mb);
      return EXIT_NOMEM;
   }
   valid = 0;
   invalid = 0;
   order = TRUE;
   first = TRUE;
   while (ReadLine(fp,cur,max,&len) == TRUE) {
      if (len > max)
         invalid = invalid + 1;
      else {
         if (ValidatePath(m,cur,len) == TRUE)
            valid = valid + 1;
         else
            invalid = invalid + 1;
         if (first == FALSE && strcmp(prev,cur) >= 0)
            order = FALSE;
         first = FALSE;
         tmp = prev;
         prev = cur;
         cur = tmp;
      }
   }
   printf("valid=%lu invalid=%lu order=",valid,invalid);
   if (order == TRUE)
      printf("OK\n");
   else
      printf("FAIL\n");
   BudgetFree(mb,cur,cap);
   BudgetFree(mb,prev,cap);
   if (invalid > 0 || order == FALSE)
      return EXIT_INVALID;
   return EXIT_OK;
}


/*
 * Una corrida de la variante sobre m, que pasa a cargo del contexto:
 * reserva sus estructuras, busca y escribe la salida (-P durante la
 * busqueda; -C o -T al terminar). Solo la busqueda queda dentro del
 * cronometraje (CPU con clock; pared con el reloj monotonico, que a
 * diferencia de gettimeofday no salta si se ajusta la hora) y de la
 * cuenta de fallos de pagina menores (getrusage). Con -NOSOLVE reserva lo
 * mismo pero no busca: es la linea base de las mediciones del proceso
 * completo, y -C y -T informan los contadores en 0. Libera toda la memoria
 */
int ProcessSingle(struct Maze1D *m, struct CmdArgs *ca, struct MemBudget *mb) {

   struct SolveCtx cx;
   struct SolveStats st;
   struct timespec t0, t1;
   struct rusage u0, u1;
   unsigned int n;
   long csc, cec, w_nsec;
   float e_cpu;

   n = m->n;
   if (InitSolveCtx(&cx,m,ca->action,ca->out_mode,mb,&st) == FALSE) {
      PrintNoMem(n,mb);
      return EXIT_NOMEM;
   }
   getrusage(RUSAGE_SELF,&u0);
   clock_gettime(CLOCK_MONOTONIC,&t0);
   csc = clock();
   if (ca->nosolve == FALSE)
      RunSolver(&cx,ca->action);
   cec = clock();
   clock_gettime(CLOCK_MONOTONIC,&t1);
   getrusage(RUSAGE_SELF,&u1);
   e_cpu = cec - csc;
   e_cpu = e_cpu / CLOCKS_PER_SEC;
   w_nsec = t1.tv_sec - t0.tv_sec;
   w_nsec = w_nsec * NSEC_PER_SEC + t1.tv_nsec - t0.tv_nsec;
   if (ca->out_mode == OUT_COUNT)
      printf("%lu\n",st.paths_found);
   if (ca->out_mode == OUT_TIME)
      printf("%u %s %lu %lu %lu %lu %lu %ld %.6f %ld.%06ld\n",n,ca->action,st.paths_found,st.nodes_visited,st.dead_ends,st.pruned,mb->peak,u1.ru_minflt - u0.ru_minflt,e_cpu,w_nsec / NSEC_PER_SEC,w_nsec % NSEC_PER_SEC / 1000);
   KillSolveCtx(&cx);
   return EXIT_OK;
}


/*
 *
 */
int main(int argc, char *argv[]) {

   struct CmdArgs ca;
   struct MemBudget mb;
   struct Maze1D *m;
   char *err;
   int code;

   err = ParseArgs(argc,argv,&ca);
   if (err != NULL) {
      fprintf(stderr,"ratmaze: %s\n",err);
      Usage(argv[0]);
      return EXIT_ARGS;
   }
   mb.used = 0;
   mb.peak = 0;
   mb.limit = ca.mem_limit;
   mb.failed = 0;
   m = LoadMaze(&ca,&mb);
   if (m == NULL) {
      if (mb.failed != 0)
         return EXIT_NOMEM;
      return EXIT_ARGS;
   }
   if (IsVariant(ca.action) == TRUE)
      return ProcessSingle(m,&ca,&mb);
   if (strcmp(ca.action,"-W") == 0) {
      WriteMaze1D(stdout,m);
      code = EXIT_OK;
   }
   else
      code = ValidateStream(m,stdin,&mb);
   KillMaze1D(m,&mb);
   return code;
}
