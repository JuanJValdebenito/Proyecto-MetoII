/*****************************************************
 *
 * mazesolve.h : contexto comun y variantes -R2D,
 *               -R2C, -R1D, -ITP, -ITI y -PR
 *
 * Programmer: Maximiliano Correa Valdes
 *             Juan Valdebenito Sanhueza
 *
 * Santiago de Chile, 7/12/2026
 *
 ****************************************************/

#include "mazeoper.h"


/*
 * Libera todo lo que el contexto tiene a su cargo: el buffer de la ruta,
 * la pila de -ITP, la vista de filas de -R2C y la grilla de la variante
 * (Maze2D o Maze1D)
 */
void KillSolveCtx(struct SolveCtx *cx) {

   unsigned long bytes;

   bytes = cx->n;
   bytes = bytes * cx->n;
   BudgetFree(cx->mb,cx->path,bytes);
   KillStackPool(cx->pool,cx->mb);
   KillRowView(cx->rows,cx->n,cx->mb);
   KillMaze2D(cx->m2,cx->mb);
   KillMaze1D(cx->m1,cx->mb);
   cx->path = NULL;
   cx->pool = NULL;
   cx->rows = NULL;
   cx->m2 = NULL;
   cx->m1 = NULL;
}


/*
 * Arma el contexto de la variante sobre m, que queda a su cargo, y
 * reserva sus estructuras fuera de lo que se cronometra: -R2D convierte
 * m a Maze2D (la consume), -R2C arma la vista de filas, -ITP reserva su
 * pila, y en -P se reserva la ruta, de N * N bytes (una ruta simple tiene
 * a lo sumo N * N - 1 pasos, mas el '\0'). Si falta memoria devuelve
 * FALSE sin dejar nada reservado
 */
unsigned char InitSolveCtx(struct SolveCtx *cx, struct Maze1D *m, char *variant, unsigned char out_mode, struct MemBudget *mb, struct SolveStats *st) {

   unsigned long bytes;
   int s;

   s = m->stride;
   cx->m1 = m;
   cx->m2 = NULL;
   cx->rows = NULL;
   cx->pool = NULL;
   cx->n = m->n;
   cx->dest = m->n * m->stride + m->n;
   cx->offsets[0] = s;
   cx->offsets[1] = -1;
   cx->offsets[2] = 1;
   cx->offsets[3] = -s;
   cx->dirs[0] = 'D';
   cx->dirs[1] = 'L';
   cx->dirs[2] = 'R';
   cx->dirs[3] = 'U';
   cx->path = NULL;
   cx->out_mode = out_mode;
   cx->mb = mb;
   cx->st = st;
   st->paths_found = 0;
   st->nodes_visited = 0;
   st->dead_ends = 0;
   st->pruned = 0;
   if (strcmp(variant,"-R2D") == 0) {
      cx->m1 = NULL;
      cx->m2 = ConvertMaze1DTo2D(m,mb);
      if (cx->m2 == NULL)
         return FALSE;
   }
   if (strcmp(variant,"-R2C") == 0) {
      cx->rows = InitRowView(m,mb);
      if (cx->rows == NULL) {
         KillSolveCtx(cx);
         return FALSE;
      }
   }
   if (strcmp(variant,"-ITP") == 0) {
      cx->pool = InitStackPool(m->n * m->n,mb);
      if (cx->pool == NULL) {
         KillSolveCtx(cx);
         return FALSE;
      }
   }
   if (out_mode == OUT_PRINT) {
      bytes = cx->n;
      bytes = bytes * cx->n;
      cx->path = BudgetCalloc(mb,bytes,1);
      if (cx->path == NULL) {
         KillSolveCtx(cx);
         return FALSE;
      }
   }
   return TRUE;
}


/*
 * Cuenta la ruta recien encontrada y, en -P, la imprime: path[0..len-1]
 * ya tiene sus direcciones
 */
void EmitPath(struct SolveCtx *cx, unsigned int len) {

   cx->st->paths_found = cx->st->paths_found + 1;
   if (cx->out_mode == OUT_PRINT) {
      cx->path[len] = '\0';
      printf("%s\n",cx->path);
   }
}


/*
 * -R2D: (r, c) esta dentro de la grilla, libre y sin visitar (isSafe de
 * la referencia de GfG)
 */
unsigned char IsSafe2D(struct SolveCtx *cx, int r, int c) {

   if (r < 0 || c < 0 || r >= cx->n || c >= cx->n)
      return FALSE;
   if (cx->m2->grid[r][c] == CELL_OPEN && cx->m2->vis[r][c] == FALSE)
      return TRUE;
   return FALSE;
}


/*
 * -R2D, con la estructura de la referencia de GfG: entra a (r, c) con
 * una ruta de depth pasos, la marca en vis, prueba D, L, R y U (el orden
 * lexicografico) y la desmarca al retroceder; el destino no se marca. Es
 * callejon si no avanza en ninguna direccion, lo que equivale a
 * decidirlo al entrar: cada descendiente restaura sus marcas antes de
 * que se pruebe la vecina siguiente
 */
void BacktrackRec2D(struct SolveCtx *cx, int r, int c, unsigned int depth) {

   unsigned char moved;

   cx->st->nodes_visited = cx->st->nodes_visited + 1;
   if (r == cx->n - 1 && c == cx->n - 1) {
      EmitPath(cx,depth);
      return;
   }
   cx->m2->vis[r][c] = TRUE;
   moved = FALSE;
   if (IsSafe2D(cx,r + 1,c) == TRUE) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'D';
      BacktrackRec2D(cx,r + 1,c,depth + 1);
   }
   if (IsSafe2D(cx,r,c - 1) == TRUE) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'L';
      BacktrackRec2D(cx,r,c - 1,depth + 1);
   }
   if (IsSafe2D(cx,r,c + 1) == TRUE) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'R';
      BacktrackRec2D(cx,r,c + 1,depth + 1);
   }
   if (IsSafe2D(cx,r - 1,c) == TRUE) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'U';
      BacktrackRec2D(cx,r - 1,c,depth + 1);
   }
   if (moved == FALSE)
      cx->st->dead_ends = cx->st->dead_ends + 1;
   cx->m2->vis[r][c] = FALSE;
}


/*
 * -R2D: busqueda desde (0,0). Con el inicio o el destino bloqueados la
 * lista es vacia en O(1), sin visitar nodos
 */
void SolveRec2D(struct SolveCtx *cx) {

   if (cx->m2->grid[0][0] == CELL_OPEN && cx->m2->grid[cx->n - 1][cx->n - 1] == CELL_OPEN)
      BacktrackRec2D(cx,0,0,0);
}


/*
 * -R2C: (r, c) esta dentro de la grilla y libre (CELL_OPEN: ni muro ni
 * marcada como visitada)
 */
unsigned char IsSafe2C(struct SolveCtx *cx, int r, int c) {

   if (r < 0 || c < 0 || r >= cx->n || c >= cx->n)
      return FALSE;
   if (cx->rows[r][c] == CELL_OPEN)
      return TRUE;
   return FALSE;
}


/*
 * -R2C: la vuelta atras de -R2D (acceso [r][c] y verificacion de
 * limites) sobre las celdas unsigned char de la Maze1D, vistas por filas
 * y sin vis: la celda se marca en el propio laberinto con un codigo de
 * direccion (CELL_DIR_D basta, porque la pila de llamadas recuerda al
 * padre) y vuelve a CELL_OPEN al retroceder
 */
void BacktrackRec2C(struct SolveCtx *cx, int r, int c, unsigned int depth) {

   unsigned char moved;

   cx->st->nodes_visited = cx->st->nodes_visited + 1;
   if (r == cx->n - 1 && c == cx->n - 1) {
      EmitPath(cx,depth);
      return;
   }
   cx->rows[r][c] = CELL_DIR_D;
   moved = FALSE;
   if (IsSafe2C(cx,r + 1,c) == TRUE) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'D';
      BacktrackRec2C(cx,r + 1,c,depth + 1);
   }
   if (IsSafe2C(cx,r,c - 1) == TRUE) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'L';
      BacktrackRec2C(cx,r,c - 1,depth + 1);
   }
   if (IsSafe2C(cx,r,c + 1) == TRUE) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'R';
      BacktrackRec2C(cx,r,c + 1,depth + 1);
   }
   if (IsSafe2C(cx,r - 1,c) == TRUE) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'U';
      BacktrackRec2C(cx,r - 1,c,depth + 1);
   }
   if (moved == FALSE)
      cx->st->dead_ends = cx->st->dead_ends + 1;
   cx->rows[r][c] = CELL_OPEN;
}


/*
 * -R2C: busqueda desde (0,0); lista vacia en O(1) si el inicio o el
 * destino estan bloqueados
 */
void SolveRec2C(struct SolveCtx *cx) {

   if (cx->rows[0][0] == CELL_OPEN && cx->rows[cx->n - 1][cx->n - 1] == CELL_OPEN)
      BacktrackRec2C(cx,0,0,0);
}


/*
 * -R1D: la vuelta atras de -R2C con una sola posicion pos en la grilla
 * con marco, que avanza con +stride, -1, +1 y -stride (offsets[0] es
 * stride): sin verificar limites, porque el marco es muro, y sin doble
 * indireccion. Marca las celdas como -R2C
 */
void BacktrackRec1D(struct SolveCtx *cx, unsigned int pos, unsigned int depth) {

   unsigned char *cells;
   unsigned char moved;

   cx->st->nodes_visited = cx->st->nodes_visited + 1;
   if (pos == cx->dest) {
      EmitPath(cx,depth);
      return;
   }
   cells = cx->m1->cells;
   cells[pos] = CELL_DIR_D;
   moved = FALSE;
   if (cells[pos + cx->offsets[0]] == CELL_OPEN) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'D';
      BacktrackRec1D(cx,pos + cx->offsets[0],depth + 1);
   }
   if (cells[pos - 1] == CELL_OPEN) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'L';
      BacktrackRec1D(cx,pos - 1,depth + 1);
   }
   if (cells[pos + 1] == CELL_OPEN) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'R';
      BacktrackRec1D(cx,pos + 1,depth + 1);
   }
   if (cells[pos - cx->offsets[0]] == CELL_OPEN) {
      moved = TRUE;
      if (cx->out_mode == OUT_PRINT)
         cx->path[depth] = 'U';
      BacktrackRec1D(cx,pos - cx->offsets[0],depth + 1);
   }
   if (moved == FALSE)
      cx->st->dead_ends = cx->st->dead_ends + 1;
   cells[pos] = CELL_OPEN;
}


/*
 * -R1D: busqueda desde el inicio (stride + 1); lista vacia en O(1) si el
 * inicio o el destino estan bloqueados
 */
void SolveRec1D(struct SolveCtx *cx) {

   unsigned int start;

   start = cx->m1->stride + 1;
   if (cx->m1->cells[start] == CELL_OPEN && cx->m1->cells[cx->dest] == CELL_OPEN)
      BacktrackRec1D(cx,start,0);
}


/*
 * -ITP, patron mlists-2023.c: vuelta atras iterativa con una pila
 * explicita que guarda la direccion de cada paso de la ruta en curso
 * (dir[0..top]). d es la proxima direccion por probar desde pos; al
 * agotarla, el padre se recupera con pos - offsets[dir[top]] y sigue con
 * la direccion siguiente. Al destino no se entra: se emite la ruta y se
 * sigue probando. moved dice si la celda actual ya avanzo (callejon si
 * se agota sin avanzar). Las celdas se marcan como en -R1D
 */
void SolveIterPool(struct SolveCtx *cx) {

   struct StackPool *sp;
   unsigned char *cells;
   unsigned int start, pos, next, d;
   unsigned char moved;

   sp = cx->pool;
   cells = cx->m1->cells;
   start = cx->m1->stride + 1;
   if (cells[start] != CELL_OPEN || cells[cx->dest] != CELL_OPEN)
      return;
   cx->st->nodes_visited = cx->st->nodes_visited + 1;
   if (start == cx->dest) {
      EmitPath(cx,0);
      return;
   }
   cells[start] = CELL_DIR_D;
   sp->top = NIL;
   pos = start;
   d = 0;
   moved = FALSE;
   while (sp->top != NIL || d < 4) {
      if (d < 4) {
         next = pos + cx->offsets[d];
         if (cells[next] == CELL_OPEN) {
            moved = TRUE;
            if (cx->out_mode == OUT_PRINT)
               cx->path[sp->top + 1] = cx->dirs[d];
            cx->st->nodes_visited = cx->st->nodes_visited + 1;
            if (next == cx->dest) {
               EmitPath(cx,sp->top + 2);
               d = d + 1;
            }
            else {
               sp->top = sp->top + 1;
               sp->dir[sp->top] = d;
               cells[next] = CELL_DIR_D;
               pos = next;
               d = 0;
               moved = FALSE;
            }
         }
         else
            d = d + 1;
      }
      else {
         if (moved == FALSE)
            cx->st->dead_ends = cx->st->dead_ends + 1;
         cells[pos] = CELL_OPEN;
         d = sp->dir[sp->top];
         sp->top = sp->top - 1;
         pos = pos - cx->offsets[d];
         d = d + 1;
         moved = TRUE;
      }
   }
   if (moved == FALSE)
      cx->st->dead_ends = cx->st->dead_ends + 1;
   cells[start] = CELL_OPEN;
}


/*
 * -ITI: vuelta atras iterativa sin pila. Al avanzar por la direccion d se
 * escribe CELL_DIR_D + d en la celda nueva; al agotarla, ese codigo dice
 * por donde volver al padre, que sigue con d + 1. El inicio se reconoce
 * por posicion y al destino no se entra: 0 B extra. depth es el largo de
 * la ruta hasta pos, y moved, como en -ITP
 */
void SolveIterInPlace(struct SolveCtx *cx) {

   unsigned char *cells;
   unsigned int start, pos, next, d, depth;
   unsigned char moved;

   cells = cx->m1->cells;
   start = cx->m1->stride + 1;
   if (cells[start] != CELL_OPEN || cells[cx->dest] != CELL_OPEN)
      return;
   cx->st->nodes_visited = cx->st->nodes_visited + 1;
   if (start == cx->dest) {
      EmitPath(cx,0);
      return;
   }
   cells[start] = CELL_DIR_D;
   pos = start;
   d = 0;
   depth = 0;
   moved = FALSE;
   while (pos != start || d < 4) {
      if (d < 4) {
         next = pos + cx->offsets[d];
         if (cells[next] == CELL_OPEN) {
            moved = TRUE;
            if (cx->out_mode == OUT_PRINT)
               cx->path[depth] = cx->dirs[d];
            cx->st->nodes_visited = cx->st->nodes_visited + 1;
            if (next == cx->dest) {
               EmitPath(cx,depth + 1);
               d = d + 1;
            }
            else {
               cells[next] = CELL_DIR_D + d;
               pos = next;
               depth = depth + 1;
               d = 0;
               moved = FALSE;
            }
         }
         else
            d = d + 1;
      }
      else {
         if (moved == FALSE)
            cx->st->dead_ends = cx->st->dead_ends + 1;
         d = cells[pos] - CELL_DIR_D;
         cells[pos] = CELL_OPEN;
         pos = pos - cx->offsets[d];
         depth = depth - 1;
         d = d + 1;
         moved = TRUE;
      }
   }
   if (moved == FALSE)
      cx->st->dead_ends = cx->st->dead_ends + 1;
   cells[start] = CELL_OPEN;
}


/*
 * -PR: cantidad de vecinas libres (CELL_OPEN) de pos
 */
unsigned int FreeDegree(struct SolveCtx *cx, unsigned int pos) {

   unsigned char *cells;
   unsigned int k, d;

   cells = cx->m1->cells;
   k = 0;
   for (d = 0; d < 4; d = d + 1)
      if (cells[pos + cx->offsets[d]] == CELL_OPEN)
         k = k + 1;
   return k;
}


/*
 * -PR, primera pasada: alcanzabilidad desde el destino, con un recorrido
 * en profundidad in-place que usa los codigos de direccion de -ITI pero
 * no desmarca al retroceder, asi que visita cada celda una vez (O(N^2),
 * 0 B extra). La raiz, el destino, se reconoce por posicion. Despues, las
 * celdas alcanzadas vuelven a CELL_OPEN y las libres no alcanzadas pasan
 * a CELL_WALL: ninguna ruta pasa por ellas. Devuelve cuantas elimino
 */
unsigned long PruneUnreachable(struct SolveCtx *cx) {

   unsigned char *cells;
   unsigned int pos, next, d;
   unsigned long pruned;

   cells = cx->m1->cells;
   pos = cx->dest;
   cells[pos] = CELL_DIR_D;
   d = 0;
   while (pos != cx->dest || d < 4) {
      if (d < 4) {
         next = pos + cx->offsets[d];
         if (cells[next] == CELL_OPEN) {
            cells[next] = CELL_DIR_D + d;
            pos = next;
            d = 0;
         }
         else
            d = d + 1;
      }
      else {
         d = cells[pos] - CELL_DIR_D;
         pos = pos - cx->offsets[d];
         d = d + 1;
      }
   }
   pruned = 0;
   for (pos = 0; pos < cx->m1->nbytes; pos = pos + 1) {
      if (cells[pos] == CELL_OPEN) {
         cells[pos] = CELL_WALL;
         pruned = pruned + 1;
      }
      if (cells[pos] > CELL_OPEN)
         cells[pos] = CELL_OPEN;
   }
   return pruned;
}


/*
 * -PR, segunda pasada: elimina los callejones. Una celda libre distinta
 * del inicio y del destino con a lo sumo una vecina libre no puede estar
 * en el interior de una ruta simple (necesita una vecina para entrar y
 * otra para salir), asi que pasa a CELL_WALL. Al eliminarla solo pierde
 * grado su unica vecina, y se sigue por ella mientras quede con grado
 * <= 1. Cada celda se elimina a lo sumo una vez: O(N^2), 0 B extra.
 * Devuelve cuantas elimino
 */
unsigned long PruneDeadEnds(struct SolveCtx *cx) {

   unsigned char *cells;
   unsigned int start, first, pos, next, d;
   unsigned long pruned;

   cells = cx->m1->cells;
   start = cx->m1->stride + 1;
   pruned = 0;
   for (first = start; first <= cx->dest; first = first + 1) {
      pos = first;
      while (pos != start && pos != cx->dest && cells[pos] == CELL_OPEN && FreeDegree(cx,pos) <= 1) {
         cells[pos] = CELL_WALL;
         pruned = pruned + 1;
         next = pos;
         for (d = 0; d < 4; d = d + 1)
            if (cells[pos + cx->offsets[d]] == CELL_OPEN)
               next = pos + cx->offsets[d];
         pos = next;
      }
   }
   return pruned;
}


/*
 * -PR: poda exacta (alcanzabilidad desde el destino y callejones) y luego
 * la busqueda de -ITI sobre lo que queda. La poda es parte de la busqueda
 * y se cronometra; pruned cuenta las celdas que elimina. Si el inicio no
 * llega al destino, la primera pasada lo convierte en muro y la busqueda
 * termina sin visitar nodos. Con el inicio o el destino bloqueados, lista
 * vacia en O(1)
 */
void SolvePruned(struct SolveCtx *cx) {

   unsigned int start;

   start = cx->m1->stride + 1;
   if (cx->m1->cells[start] != CELL_OPEN || cx->m1->cells[cx->dest] != CELL_OPEN)
      return;
   cx->st->pruned = PruneUnreachable(cx);
   cx->st->pruned = cx->st->pruned + PruneDeadEnds(cx);
   SolveIterInPlace(cx);
}


/*
 * Busqueda de la variante sobre el contexto ya armado: es lo unico que
 * se cronometra
 */
void RunSolver(struct SolveCtx *cx, char *variant) {

   if (strcmp(variant,"-R2D") == 0)
      SolveRec2D(cx);
   if (strcmp(variant,"-R2C") == 0)
      SolveRec2C(cx);
   if (strcmp(variant,"-R1D") == 0)
      SolveRec1D(cx);
   if (strcmp(variant,"-ITP") == 0)
      SolveIterPool(cx);
   if (strcmp(variant,"-ITI") == 0)
      SolveIterInPlace(cx);
   if (strcmp(variant,"-PR") == 0)
      SolvePruned(cx);
}
