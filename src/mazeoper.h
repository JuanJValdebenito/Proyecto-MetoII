/*****************************************************
 *
 * mazeoper.h : presupuesto de memoria, lectura de
 *              numeros, Init/Kill de las grillas, la
 *              vista de filas y la pila, E/S,
 *              generador y ValidatePath
 *
 * Programmer: Maximiliano Correa Valdes
 *             Juan Valdebenito Sanhueza
 *
 * Santiago de Chile, 7/12/2026
 *
 ****************************************************/

#include "mazedef.h"


/*
 * Convierte s a un unsigned long en [0, max] con strtoul. Rechaza el
 * signo, el texto sobrante y el desborde (strtoul devuelve su maximo,
 * que supera a max); si falla, no modifica *out
 */
unsigned char ParseUnsigned(char *s, unsigned long max, unsigned long *out) {

   unsigned long v;
   char *end;

   if (s[0] < '0' || s[0] > '9')
      return FALSE;
   v = strtoul(s,&end,10);
   if (*end != '\0' || v > max)
      return FALSE;
   *out = v;
   return TRUE;
}


/*
 * Convierte s a float con strtod; rechaza el signo y el texto sobrante
 */
unsigned char ParseFloat(char *s, float *out) {

   char *end;

   if ((s[0] < '0' || s[0] > '9') && s[0] != '.')
      return FALSE;
   *out = strtod(s,&end);
   if (*end != '\0')
      return FALSE;
   return TRUE;
}


/*
 * calloc con contabilidad. Rechaza sin llamar a calloc si count * size
 * desborda o supera el presupuesto; si falla, deja en mb->failed los
 * bytes pedidos (~0 si no caben en un unsigned long)
 */
void *BudgetCalloc(struct MemBudget *mb, unsigned long count, unsigned long size) {

   unsigned long bytes;
   void *p;

   bytes = count * size;
   if (size != 0 && bytes / size != count) {
      mb->failed = ~0UL;
      return NULL;
   }
   if (mb->limit != 0 && bytes > mb->limit - mb->used) {
      mb->failed = bytes;
      return NULL;
   }
   p = calloc(count,size);
   if (p == NULL) {
      mb->failed = bytes;
      return NULL;
   }
   mb->used = mb->used + bytes;
   if (mb->used > mb->peak)
      mb->peak = mb->used;
   return p;
}


/*
 * free con contabilidad: bytes es el mismo count * size del pedido
 */
void BudgetFree(struct MemBudget *mb, void *p, unsigned long bytes) {

   if (p != NULL) {
      free(p);
      mb->used = mb->used - bytes;
   }
}


/*
 * Mensaje de falta de memoria (codigo EXIT_NOMEM) con el pedido que fallo
 */
void PrintNoMem(unsigned long n, struct MemBudget *mb) {

   fprintf(stderr,"OUT_OF_MEMORY n=%lu bytes=%lu\n",n,mb->failed);
}


/*
 * Libera las filas que se alcanzaron a reservar y el arreglo de filas
 * (addmatrix.c olvida este ultimo free)
 */
void KillMatrix(int **a, unsigned int n, struct MemBudget *mb) {

   unsigned int i;

   if (a != NULL) {
      for (i = 0; i < n; i = i + 1)
         BudgetFree(mb,a[i],n * sizeof(int));
      BudgetFree(mb,a,n * sizeof(int *));
   }
}


/*
 * Patron de addmatrix.c: n filas de n int, cada una con su calloc
 */
int **InitMatrix(unsigned int n, struct MemBudget *mb) {

   unsigned int i;
   int **a;

   a = BudgetCalloc(mb,n,sizeof(int *));
   if (a == NULL)
      return NULL;
   for (i = 0; i < n; i = i + 1) {
      a[i] = BudgetCalloc(mb,n,sizeof(int));
      if (a[i] == NULL) {
         KillMatrix(a,n,mb);
         return NULL;
      }
   }
   return a;
}


/*
 *
 */
void KillMaze1D(struct Maze1D *m, struct MemBudget *mb) {

   if (m != NULL) {
      BudgetFree(mb,m->cells,m->nbytes);
      BudgetFree(mb,m,sizeof(struct Maze1D));
   }
}


/*
 * Grilla de (n + 2) x (n + 2) en un solo bloque: calloc la deja en
 * CELL_WALL, incluido el marco centinela
 */
struct Maze1D *InitMaze1D(unsigned int n, struct MemBudget *mb) {

   struct Maze1D *m;
   unsigned long nl;

   m = BudgetCalloc(mb,1,sizeof(struct Maze1D));
   if (m == NULL)
      return NULL;
   nl = n;
   m->n = n;
   m->stride = n + 2;
   m->nbytes = (nl + 2) * (nl + 2);
   m->cells = BudgetCalloc(mb,m->nbytes,1);
   if (m->cells == NULL) {
      KillMaze1D(m,mb);
      return NULL;
   }
   return m;
}


/*
 *
 */
void KillMaze2D(struct Maze2D *m, struct MemBudget *mb) {

   if (m != NULL) {
      KillMatrix(m->grid,m->n,mb);
      KillMatrix(m->vis,m->n,mb);
      BudgetFree(mb,m,sizeof(struct Maze2D));
   }
}


/*
 * Para -R2D. Consume src (la libera siempre, tambien si falla): reserva
 * grid, copia las celdas, libera src y recien entonces reserva vis, asi
 * que el pico es 8N^2 mas los punteros de fila y no 9N^2. vis no se
 * escribe por adelantado: sus fallos de pagina caen dentro del solver
 */
struct Maze2D *ConvertMaze1DTo2D(struct Maze1D *src, struct MemBudget *mb) {

   struct Maze2D *m;
   unsigned int r, c, pos;

   m = BudgetCalloc(mb,1,sizeof(struct Maze2D));
   if (m == NULL) {
      KillMaze1D(src,mb);
      return NULL;
   }
   m->n = src->n;
   m->grid = InitMatrix(m->n,mb);
   if (m->grid == NULL) {
      KillMaze1D(src,mb);
      KillMaze2D(m,mb);
      return NULL;
   }
   for (r = 0; r < m->n; r = r + 1) {
      pos = (r + 1) * src->stride + 1;
      for (c = 0; c < m->n; c = c + 1)
         m->grid[r][c] = src->cells[pos + c];
   }
   KillMaze1D(src,mb);
   m->vis = InitMatrix(m->n,mb);
   if (m->vis == NULL) {
      KillMaze2D(m,mb);
      return NULL;
   }
   return m;
}


/*
 * Libera solo los punteros de fila: las celdas son de la Maze1D
 */
void KillRowView(unsigned char **rows, unsigned int n, struct MemBudget *mb) {

   BudgetFree(mb,rows,n * sizeof(unsigned char *));
}


/*
 * Para -R2C: n punteros de fila sobre el bloque de la Maze1D, sin copiar
 * celdas ni liberarla (rows[r][c] es la celda (r, c), dentro del marco),
 * asi que el pico es (N + 2)^2 + 8N y no ~2N^2
 */
unsigned char **InitRowView(struct Maze1D *m, struct MemBudget *mb) {

   unsigned char **rows;
   unsigned int r;

   rows = BudgetCalloc(mb,m->n,sizeof(unsigned char *));
   if (rows == NULL)
      return NULL;
   for (r = 0; r < m->n; r = r + 1)
      rows[r] = m->cells + (r + 1) * m->stride + 1;
   return rows;
}


/*
 *
 */
void KillStackPool(struct StackPool *sp, struct MemBudget *mb) {

   if (sp != NULL) {
      BudgetFree(mb,sp->dir,sp->cap);
      BudgetFree(mb,sp,sizeof(struct StackPool));
   }
}


/*
 * Para -ITP, patron mlists-2023.c: pila contigua de cap direcciones,
 * reservada para el peor caso (un camino simple da a lo sumo N * N - 1
 * pasos), vacia (top = NIL)
 */
struct StackPool *InitStackPool(unsigned int cap, struct MemBudget *mb) {

   struct StackPool *sp;

   sp = BudgetCalloc(mb,1,sizeof(struct StackPool));
   if (sp == NULL)
      return NULL;
   sp->top = NIL;
   sp->cap = cap;
   sp->dir = BudgetCalloc(mb,cap,1);
   if (sp->dir == NULL) {
      KillStackPool(sp,mb);
      return NULL;
   }
   return sp;
}


/*
 * Lee N y luego N x N valores 0/1 por filas, separados por espacios o
 * saltos de linea (%s salta tambien los '\r'). Cada valor se lee como
 * palabra y no con %d, que en glibc convierte 4294967297 en 1. Imprime
 * el motivo del error y devuelve NULL (mb->failed != 0 si falto memoria)
 */
struct Maze1D *ReadMaze1D(FILE *fp, struct MemBudget *mb) {

   struct Maze1D *m;
   unsigned long n;
   unsigned int r, c, pos;
   unsigned char ok;
   char buf[TOKEN_LEN];

   n = 0;
   ok = FALSE;
   if (fscanf(fp,"%31s",buf) == 1 && strlen(buf) < TOKEN_LEN - 1)
      ok = ParseUnsigned(buf,N_LIMIT,&n);
   if (ok == FALSE || n == 0) {
      fprintf(stderr,"ratmaze: N debe ser un entero entre 1 y %u\n",N_LIMIT);
      return NULL;
   }
   m = InitMaze1D(n,mb);
   if (m == NULL) {
      PrintNoMem(n,mb);
      return NULL;
   }
   for (r = 0; r < m->n; r = r + 1) {
      pos = (r + 1) * m->stride + 1;
      for (c = 0; c < m->n; c = c + 1) {
         if (fscanf(fp,"%2s",buf) != 1 || (buf[0] != '0' && buf[0] != '1') || buf[1] != '\0') {
            fprintf(stderr,"ratmaze: la celda (%u,%u) falta o no es 0 ni 1\n",r,c);
            KillMaze1D(m,mb);
            return NULL;
         }
         m->cells[pos + c] = buf[0] - '0';
      }
   }
   if (fscanf(fp,"%1s",buf) == 1) {
      fprintf(stderr,"ratmaze: texto sobrante despues de las %u x %u celdas\n",m->n,m->n);
      KillMaze1D(m,mb);
      return NULL;
   }
   return m;
}


/*
 * kind 0: grilla abierta (OEIS A007764)
 */
void GenerateOpen(struct Maze1D *m) {

   unsigned int r, c, pos;

   for (r = 0; r < m->n; r = r + 1) {
      pos = (r + 1) * m->stride + 1;
      for (c = 0; c < m->n; c = c + 1)
         m->cells[pos + c] = CELL_OPEN;
   }
}


/*
 * kind 1: percolacion pura, cada celda libre con probabilidad p. Los
 * casos p <= 0 y p >= 1 van aparte porque float redondea a 1.0 los
 * rand() mas altos. El inicio y el destino se fuerzan libres
 */
void GenerateRandom(struct Maze1D *m, float p) {

   unsigned int r, c, pos;
   float u;

   if (p >= 1)
      GenerateOpen(m);
   if (p > 0 && p < 1)
      for (r = 0; r < m->n; r = r + 1) {
         pos = (r + 1) * m->stride + 1;
         for (c = 0; c < m->n; c = c + 1) {
            u = rand();
            u = u / RAND_MAX;
            if (u < p)
               m->cells[pos + c] = CELL_OPEN;
         }
      }
   m->cells[m->stride + 1] = CELL_OPEN;
   m->cells[m->n * m->stride + m->n] = CELL_OPEN;
}


/*
 * kind 2, N = 1 (mod 4): filas pares abiertas y cada fila impar con una
 * sola abertura, alternando a la derecha (r = 1 mod 4) y a la izquierda
 * (r = 3 mod 4). Ruta unica de (N-1)(N+3)/2 pasos
 */
void GenerateSnake(struct Maze1D *m) {

   unsigned int r, c, pos;

   for (r = 0; r < m->n; r = r + 1) {
      pos = (r + 1) * m->stride + 1;
      if (r % 2 == 0)
         for (c = 0; c < m->n; c = c + 1)
            m->cells[pos + c] = CELL_OPEN;
      if (r % 4 == 1)
         m->cells[pos + m->n - 1] = CELL_OPEN;
      if (r % 4 == 3)
         m->cells[pos] = CELL_OPEN;
   }
}


/*
 * kind 3, N impar: laberinto perfecto por arbol binario con raiz en
 * (0,0). Las salas estan en (fila par, columna par) y cada una se une
 * a la de arriba o a la de la izquierda: ruta unica y profundidad de
 * busqueda <= 2(N-1)
 */
void GeneratePerfect(struct Maze1D *m) {

   unsigned int r, c, pos;

   for (r = 0; r < m->n; r = r + 2) {
      pos = (r + 1) * m->stride + 1;
      for (c = 0; c < m->n; c = c + 2) {
         m->cells[pos + c] = CELL_OPEN;
         if (r == 0 && c > 0)
            m->cells[pos + c - 1] = CELL_OPEN;
         if (r > 0 && c == 0)
            m->cells[pos + c - m->stride] = CELL_OPEN;
         if (r > 0 && c > 0) {
            if (rand() % 2 == 0)
               m->cells[pos + c - m->stride] = CELL_OPEN;
            else
               m->cells[pos + c - 1] = CELL_OPEN;
         }
      }
   }
}


/*
 * Familias deterministas: misma semilla, mismo laberinto (en la misma
 * libc). El llamador ya valido kind (0..3) y N (kind 2: N = 1 mod 4;
 * kind 3: N impar), asi que NULL solo significa falta de memoria
 */
struct Maze1D *GenerateMaze1D(unsigned int n, float p, unsigned int seed, unsigned char kind, struct MemBudget *mb) {

   struct Maze1D *m;

   m = InitMaze1D(n,mb);
   if (m == NULL)
      return NULL;
   srand(seed);
   if (kind == KIND_OPEN)
      GenerateOpen(m);
   if (kind == KIND_RANDOM)
      GenerateRandom(m,p);
   if (kind == KIND_SNAKE)
      GenerateSnake(m);
   if (kind == KIND_PERFECT)
      GeneratePerfect(m);
   return m;
}


/*
 * Formato de entrada: N en la primera linea y una fila por linea, con
 * los valores separados por un espacio
 */
void WriteMaze1D(FILE *fp, struct Maze1D *m) {

   unsigned int r, c, pos;

   fprintf(fp,"%u\n",m->n);
   for (r = 0; r < m->n; r = r + 1) {
      pos = (r + 1) * m->stride + 1;
      fprintf(fp,"%d",m->cells[pos]);
      for (c = 1; c < m->n; c = c + 1)
         fprintf(fp," %d",m->cells[pos + c]);
      fprintf(fp,"\n");
   }
}


/*
 * Oraculo independiente de las variantes: la ruta parte en (0,0),
 * termina en (N-1,N-1) y solo pisa celdas libres, sin repetirlas. Marca
 * cada celda con el codigo de la direccion por la que entro y al final
 * vuelve por esos codigos hasta el inicio, restaurandolas: O(len), 0 B
 * extra y el laberinto queda sin cambios
 */
unsigned char ValidatePath(struct Maze1D *m, char *path, unsigned int len) {

   unsigned int start, dest, pos, i, d;
   int s, offsets[4];
   unsigned char ok;
   char *dirs;

   s = m->stride;
   offsets[0] = s;
   offsets[1] = -1;
   offsets[2] = 1;
   offsets[3] = -s;
   dirs = "DLRU";
   start = m->stride + 1;
   dest = m->n * m->stride + m->n;
   if (m->cells[start] != CELL_OPEN)
      return FALSE;
   m->cells[start] = CELL_DIR_D;
   pos = start;
   ok = TRUE;
   i = 0;
   while (ok == TRUE && i < len) {
      d = 0;
      while (d < 4 && dirs[d] != path[i])
         d = d + 1;
      if (d == 4 || m->cells[pos + offsets[d]] != CELL_OPEN)
         ok = FALSE;
      else {
         pos = pos + offsets[d];
         m->cells[pos] = CELL_DIR_D + d;
         i = i + 1;
      }
   }
   if (pos != dest)
      ok = FALSE;
   while (pos != start) {
      d = m->cells[pos] - CELL_DIR_D;
      m->cells[pos] = CELL_OPEN;
      pos = pos - offsets[d];
   }
   m->cells[start] = CELL_OPEN;
   return ok;
}
