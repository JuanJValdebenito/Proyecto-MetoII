/*****************************************************
 *
 * mazedef.h : constantes y estructuras de datos de
 *             Rat in a Maze (todas las rutas)
 *
 * Programmer: Maximiliano Correa Valdes
 *             Juan Valdebenito Sanhueza
 *
 * Santiago de Chile, 7/12/2026
 *
 ****************************************************/

#define FALSE 0
#define TRUE 1
#define NIL -1

#define CELL_WALL 0      /* Celda bloqueada, podada o borde centinela */
#define CELL_OPEN 1      /* Celda libre no visitada */
#define CELL_DIR_D 2     /* Visitada, entrando por D (+stride) */
#define CELL_DIR_L 3     /* Visitada, entrando por L (-1) */
#define CELL_DIR_R 4     /* Visitada, entrando por R (+1) */
#define CELL_DIR_U 5     /* Visitada, entrando por U (-stride) */

#define KIND_OPEN 0      /* Grilla abierta: OEIS A007764 */
#define KIND_RANDOM 1    /* Percolacion pura: celda libre con probabilidad p */
#define KIND_SNAKE 2     /* Serpentina, N = 1 (mod 4): ruta unica de (N-1)(N+3)/2 pasos */
#define KIND_PERFECT 3   /* Perfecto por arbol binario con raiz en (0,0), N impar */

#define N_LIMIT 65533U          /* Mayor N con (N+2)^2 < 2^32: pos cabe en unsigned int */
#define SEED_LIMIT 4294967295UL  /* 2^32 - 1: srand recibe un unsigned int */
#define TOKEN_LEN 32             /* Buffer de ReadMaze1D para una palabra ("%31s") */

#define OUT_PRINT 0      /* -P: una ruta por linea (lista vacia = 0 lineas) */
#define OUT_COUNT 1      /* -C: solo el numero de rutas */
#define OUT_TIME 2       /* -T: una linea tabular para los experimentos */

#define EXIT_OK 0
#define EXIT_ARGS 1      /* Argumentos, formato o archivo invalidos */
#define EXIT_NOMEM 2     /* OUT_OF_MEMORY: presupuesto interno o calloc == NULL */
#define EXIT_INVALID 3   /* -VAL encontro rutas invalidas o fuera de orden */

#define MEM_LIMIT_DEFAULT 1073741824UL   /* 1 GiB = 2^30 bytes */
#define MEM_LIMIT_MAX 1099511627776UL    /* 1 TiB = 2^40 bytes: mayor valor de -MEM */

#define NSEC_PER_SEC 1000000000L   /* clock_gettime: nanosegundos por segundo (-T) */


/* Contabilidad central de toda la memoria pedida */
struct MemBudget {

   unsigned long used;     /* Bytes reservados en este momento */
   unsigned long peak;     /* Maximo que alcanzo used */
   unsigned long limit;    /* 0 = sin control interno (-MEM 0) */
   unsigned long failed;   /* Bytes del pedido que fallo; 0 si ninguno fallo */
};


/* -R2D: estructura de la referencia de GfG (patron InitMatrix de addmatrix.c) */
struct Maze2D {

   unsigned int n;
   int **grid;             /* 1 libre, 0 muro; se llena antes de liberar la Maze1D */
   int **vis;              /* Se reserva despues de liberar la Maze1D: pico 8N^2 */
};


/* -R2C (bajo una vista de filas), -R1D, -ITP, -ITI y -PR */
struct Maze1D {

   unsigned int n;
   unsigned int stride;    /* n + 2: marco centinela de muros */
   unsigned long nbytes;   /* stride * stride */
   unsigned char *cells;   /* calloc deja todo en CELL_WALL, incluido el marco */
};


/* -ITP, patron mlists-2023.c: solo la direccion tomada en cada nivel */
struct StackPool {

   int top;                /* NIL = pila vacia */
   unsigned int cap;       /* n * n: un camino simple no pasa por mas de n * n celdas */
   unsigned char *dir;
};


/* Telemetria con las mismas definiciones en todas las variantes */
struct SolveStats {

   unsigned long paths_found;
   unsigned long nodes_visited;   /* Entradas a una celda, incluidas la de inicio y cada llegada al destino */
   unsigned long dead_ends;       /* Entradas a una celda distinta del destino sin vecina libre */
   unsigned long pruned;          /* Celdas eliminadas por la poda (solo -PR) */
};


/* Contexto unico: las recursivas reciben solo (cx, posicion, profundidad) */
struct SolveCtx {

   struct Maze1D *m1;      /* -R2C, -R1D, -ITP, -ITI y -PR */
   struct Maze2D *m2;      /* -R2D */
   unsigned char **rows;   /* -R2C: rows[r] = m1->cells + (r + 1) * stride + 1, sin copia */
   struct StackPool *pool; /* -ITP: pila de direcciones con cap = N * N */
   int n;                 /* Copia int de N: limites de -R2D y -R2C sin comparar con signo distinto */
   unsigned int dest;      /* Posicion del destino en la grilla con marco */
   int offsets[4];         /* stride, -1, 1, -stride (orden D, L, R, U) */
   char dirs[4];           /* 'D', 'L', 'R', 'U' */
   char *path;             /* Ruta en curso, N * N bytes (solo en -P) */
   unsigned char out_mode; /* OUT_PRINT, OUT_COUNT u OUT_TIME */
   struct MemBudget *mb;
   struct SolveStats *st;
};


/* Linea de comandos ya validada (ratmaze.c) */
struct CmdArgs {

   char *source;            /* Archivo o "-" (stdin); NULL con -GEN */
   char *action;            /* "-W", "-VAL" o una variante */
   unsigned int n;          /* -GEN: N, p, semilla y kind */
   float p;
   unsigned int seed;
   unsigned char kind;
   unsigned char out_mode;  /* OUT_PRINT, OUT_COUNT u OUT_TIME */
   unsigned char nosolve;   /* -NOSOLVE */
   unsigned long mem_limit; /* -MEM; por defecto MEM_LIMIT_DEFAULT */
};
