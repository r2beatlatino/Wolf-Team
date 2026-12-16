/*
 * wolf_d3d9.c — nuestro d3d9.dll para Wolf Team: MODO VENTANA con escalado, nada mas.
 *
 * Se pone en la carpeta del juego. Windows lo carga en vez del Direct3D 9 del sistema; este carga el de
 * verdad (GetSystemDirectory\d3d9.dll) y le pasa todo. Solo cambia:
 *
 *   1. CreateDevice y Reset: el juego pide pantalla completa (medido: 1152x870 y luego 1024x768); aqui se
 *      convierte en ventana (Windowed=TRUE). El juego sigue dibujando a SU resolucion y Direct3D estira la
 *      imagen a la ventana al presentar (Present sin rectangulos): no hay cadena propia ni shaders por cuadro.
 *   2. La ventana: barra de titulo (mover, minimizar), tamano pedido (800x600 por defecto), el juego no la
 *      vuelve a agrandar ni a poner encima de todo ni a minimizar, y no se pausa al perder el foco
 *      (para tener varias cuentas a la vez).
 *   3. El raton: la pantalla se "estira" alrededor de la esquina del area de dibujo para que esa area mida
 *      lo que la imagen del juego. El ejecutable esta empaquetado y salta la entrada de user32, asi que la
 *      posicion del cursor y los mensajes del raton se escalan en win32u (NtUserGetCursorPos,
 *      NtUserPeekMessage, NtUserGetMessage), por donde pasa todo; las cuentas de Windows (ScreenToClient...)
 *      dan entonces la posicion correcta. En user32 quedan SetCursorPos, ClipCursor, GetCursorInfo y los
 *      rectangulos de la ventana para el codigo que si pasa por ahi (CShell).
 *
 *   4. La pagina de RANK (un Internet Explorer incrustado): la direccion del ranking real se cambia por WT_RANKING
 *      (la del servidor local) y el cuadro se pone a la escala de la ventana; sin escalar tapaba la X de cerrar.
 *   5. El boton TUTORIAL no hace nada (WT_SIN_TUTORIAL=1): un byte del juego en memoria, los archivos no se tocan.
 *
 * Sin antitrampas, sin conexiones, sin hilos ni revisiones periodicas. Configuracion (la pone jugar.py en el
 * entorno de cada copia; si no, wolf_d3d9.ini junto al dll, seccion [Ventana]):
 *   WT_VENTANA=1  WT_ANCHO=800  WT_ALTO=600  WT_X=-1  WT_Y=-1 (-1 = centrada)  WT_MARCO=1  WT_SIEMPRE_ACTIVO=1
 * Registro: wolf_d3d9.log junto al dll (solo lo importante: dispositivo, ventana, ganchos).
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d9.h>
#include <stdio.h>
#include <stdarg.h>
#include <oleauto.h>

/* ------------------------------------------------------------------ el d3d9 de verdad y las exportaciones */
static HMODULE g_yo, g_real;
static const char *NOMBRES[] = {
    "D3DPERF_BeginEvent", "D3DPERF_EndEvent", "D3DPERF_GetStatus", "D3DPERF_QueryRepeatFrame",
    "D3DPERF_SetMarker", "D3DPERF_SetOptions", "D3DPERF_SetRegion", "DebugSetLevel", "DebugSetMute",
    "Direct3D9EnableMaximizedWindowedModeShim", "Direct3DCreate9Ex", "Direct3DCreate9On12",
    "Direct3DCreate9On12Ex", "Direct3DShaderValidatorCreate9", "PSGPError", "PSGPSampleTexture",
};
#define NREAL (sizeof(NOMBRES) / sizeof(NOMBRES[0]))
FARPROC g_fn[NREAL];
typedef IDirect3D9 *(WINAPI *CREAR9)(UINT);
static CREAR9 g_crear;

/* Las que no tocamos saltan directo a la de verdad (sin importar su firma). */
#define PASO(i, n) __attribute__((naked)) void p_##n(void) { __asm__ __volatile__("jmp *%0" : : "m"(g_fn[i])); }
PASO(0, D3DPERF_BeginEvent) PASO(1, D3DPERF_EndEvent) PASO(2, D3DPERF_GetStatus) PASO(3, D3DPERF_QueryRepeatFrame)
PASO(4, D3DPERF_SetMarker) PASO(5, D3DPERF_SetOptions) PASO(6, D3DPERF_SetRegion) PASO(7, DebugSetLevel)
PASO(8, DebugSetMute) PASO(9, Direct3D9EnableMaximizedWindowedModeShim) PASO(10, Direct3DCreate9Ex)
PASO(11, Direct3DCreate9On12) PASO(12, Direct3DCreate9On12Ex) PASO(13, Direct3DShaderValidatorCreate9)
PASO(14, PSGPError) PASO(15, PSGPSampleTexture)

static wchar_t g_dir[MAX_PATH];      /* carpeta del dll (y del juego) */
static wchar_t g_windir[MAX_PATH];   /* para saber si quien llama es Windows */

static void apuntar(const char *fmt, ...)
{
    wchar_t ruta[MAX_PATH];
    char linea[512];
    SYSTEMTIME t;
    va_list va;
    int n;
    FILE *f;
    GetLocalTime(&t);
    n = snprintf(linea, sizeof linea, "%02d:%02d:%02d [%lu] ", t.wHour, t.wMinute, t.wSecond, GetCurrentProcessId());
    va_start(va, fmt);
    vsnprintf(linea + n, sizeof linea - n, fmt, va);
    va_end(va);
    _snwprintf(ruta, MAX_PATH, L"%ls\\wolf_d3d9.log", g_dir);
    f = _wfopen(ruta, L"a");
    if (f) { fprintf(f, "%s\n", linea); fclose(f); }
}

/* ------------------------------------------------------------------ configuracion */
static struct { int ventana, ancho, alto, x, y, marco, siempre_activo; } cfg;
static wchar_t g_ranking[512];         /* pagina local del ranking; vacia = la del juego */
static int g_sin_tutorial;

static int numero(const char *env, const wchar_t *clave, int defecto)
{
    char v[32];
    wchar_t ini[MAX_PATH];
    DWORD n = GetEnvironmentVariableA(env, v, sizeof v);
    if (n && n < sizeof v) return atoi(v);
    _snwprintf(ini, MAX_PATH, L"%ls\\wolf_d3d9.ini", g_dir);
    return (int)GetPrivateProfileIntW(L"Ventana", clave, defecto, ini);
}

static void leer_cfg(void)
{
    cfg.ventana = numero("WT_VENTANA", L"Activo", 1);
    cfg.ancho = numero("WT_ANCHO", L"Ancho", 800);
    cfg.alto = numero("WT_ALTO", L"Alto", 600);
    cfg.x = numero("WT_X", L"X", -1);
    cfg.y = numero("WT_Y", L"Y", -1);
    cfg.marco = numero("WT_MARCO", L"Marco", 1);
    cfg.siempre_activo = numero("WT_SIEMPRE_ACTIVO", L"SiempreActivo", 1);
    g_sin_tutorial = numero("WT_SIN_TUTORIAL", L"SinTutorial", 0);
    if (GetEnvironmentVariableW(L"WT_RANKING", g_ranking, 512) >= 512) g_ranking[0] = 0;
}

/* ------------------------------------------------------------------ estado de la ventana */
static HWND g_hwnd;
static WNDPROC g_proc;
static int g_bbw = 1024, g_bbh = 768;  /* lo que dibuja el juego (su "pantalla") */
static int g_cw = 1024, g_ch = 768;    /* area de la ventana */
static volatile LONG g_ajustando;
static int g_arrastrando;

/* Funciones de verdad (antes de engancharlas). */
static BOOL(WINAPI *r_SetCursorPos)(int, int);
static BOOL(WINAPI *r_ClipCursor)(const RECT *);
static BOOL(WINAPI *r_GetCursorInfo)(PCURSORINFO);
static BOOL(WINAPI *r_GetWindowRect)(HWND, LPRECT);
static BOOL(WINAPI *r_GetClientRect)(HWND, LPRECT);
static BOOL(WINAPI *r_ShowWindow)(HWND, int);

/* ¿Quien llama es el juego? (no Windows, ni Direct3D, ni este dll). Unos pocos modulos en cache. */
static struct { HMODULE m; int juego; } g_cache[16];
static int es_juego(void *dir)
{
    HMODULE m = NULL;
    wchar_t ruta[MAX_PATH];
    int i, j;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            (LPCWSTR)dir, &m))
        return 1;                                   /* codigo fuera de todo modulo: el del juego desempaquetado */
    for (i = 0; i < 16 && g_cache[i].m; i++)
        if (g_cache[i].m == m) return g_cache[i].juego;
    j = m != g_yo;
    if (j && GetModuleFileNameW(m, ruta, MAX_PATH) && !_wcsnicmp(ruta, g_windir, wcslen(g_windir))) j = 0;
    if (i < 16) { g_cache[i].m = m; g_cache[i].juego = j; }
    return j;
}
#define DEL_JUEGO (g_hwnd && es_juego(__builtin_return_address(0)))

static POINT origen(void)
{
    POINT c = {0, 0};
    ClientToScreen(g_hwnd, &c);
    return c;
}
/* La "pantalla del juego": la misma pantalla, pero estirada alrededor de la esquina del area de dibujo, para que
 * esa area mida lo que la imagen del juego (1024x768) aunque la ventana mida 800x600. Asi las cuentas del propio
 * Windows (ScreenToClient y compania, que el juego hace sin pasar por nosotros) dan la posicion correcta. */
static void a_virtual(POINT *p)    /* pantalla de verdad -> pantalla del juego */
{
    POINT c = origen();
    p->x = c.x + MulDiv(p->x - c.x, g_bbw, g_cw);
    p->y = c.y + MulDiv(p->y - c.y, g_bbh, g_ch);
}
static void a_real(POINT *p)       /* pantalla del juego -> pantalla de verdad */
{
    POINT c = origen();
    p->x = c.x + MulDiv(p->x - c.x, g_cw, g_bbw);
    p->y = c.y + MulDiv(p->y - c.y, g_ch, g_bbh);
}

/* ------------------------------------------------------------------ ganchos de user32 */
static BOOL WINAPI m_SetCursorPos(int x, int y)
{
    if (DEL_JUEGO) {
        POINT p = {x, y};
        if (GetForegroundWindow() != g_hwnd) return TRUE;   /* sin el foco no se roba el puntero */
        a_real(&p);
        return r_SetCursorPos(p.x, p.y);
    }
    return r_SetCursorPos(x, y);
}
static int g_encerrado;                 /* el raton esta encerrado por nosotros en el area de dibujo */
static int alt_apretado(void) { return (GetAsyncKeyState(VK_MENU) & 0x8000) != 0; }

static BOOL WINAPI m_ClipCursor(const RECT *r)
{
    if (DEL_JUEGO && g_encerrado && GetForegroundWindow() == g_hwnd && !alt_apretado())
        return TRUE;                                    /* jugando: lo encierra encerrar(), no se suelta */
    if (r && DEL_JUEGO && alt_apretado()) return r_ClipCursor(NULL);
    if (r && DEL_JUEGO) {
        /* el juego encierra el raton en "su ventana" tal como la cree (el borde exterior, medido 15/12): se
         * encierra en el area de dibujo de verdad */
        RECT c, cli;
        POINT o;
        if (GetForegroundWindow() != g_hwnd) return r_ClipCursor(NULL);
        o = origen();
        r_GetClientRect(g_hwnd, &cli);
        c.left = o.x; c.top = o.y; c.right = o.x + cli.right; c.bottom = o.y + cli.bottom;
        return r_ClipCursor(&c);
    }
    return r_ClipCursor(r);
}
static BOOL WINAPI m_GetCursorInfo(PCURSORINFO ci)
{
    BOOL r = r_GetCursorInfo(ci);
    if (r && ci && DEL_JUEGO) a_virtual(&ci->ptScreenPos);
    return r;
}
static BOOL WINAPI m_GetWindowRect(HWND h, LPRECT r)
{
    if (h == g_hwnd && r && DEL_JUEGO) {                /* sin marco, del tamano de la imagen */
        POINT o = origen();
        SetRect(r, o.x, o.y, o.x + g_bbw, o.y + g_bbh);
        return TRUE;
    }
    return r_GetWindowRect(h, r);
}
static BOOL WINAPI m_GetClientRect(HWND h, LPRECT r)
{
    if (h == g_hwnd && r && DEL_JUEGO) { SetRect(r, 0, 0, g_bbw, g_bbh); return TRUE; }
    return r_GetClientRect(h, r);
}
static BOOL WINAPI m_ShowWindow(HWND h, int cmd)
{
    if (h == g_hwnd && DEL_JUEGO && (cmd == SW_MINIMIZE || cmd == SW_SHOWMINIMIZED || cmd == SW_SHOWMINNOACTIVE
                                     || cmd == SW_FORCEMINIMIZE || cmd == SW_MAXIMIZE))
        return TRUE;                                    /* el juego no minimiza ni maximiza su ventana */
    return r_ShowWindow(h, cmd);
}


/* Engancha una funcion de user32: "mov edi,edi" con 5 bytes libres antes (parche en caliente) o
 * "jmp [puntero]" (se cambia el puntero). Medido en SysWOW64\user32.dll de Windows 11. */
static int enganchar(HMODULE u32, const char *nombre, void *nuestra, void **real)
{
    BYTE *p = (BYTE *)GetProcAddress(u32, nombre);
    DWORD v;
    if (!p) return 0;
    if (p[0] == 0xFF && p[1] == 0x25) {
        void **ptr = *(void ***)(p + 2);
        if (!VirtualProtect(ptr, sizeof(void *), PAGE_READWRITE, &v)) return 0;
        *real = *ptr;
        *ptr = nuestra;
        VirtualProtect(ptr, sizeof(void *), v, &v);
        return 1;
    }
    if (p[0] == 0x8B && p[1] == 0xFF) {
        int i;
        for (i = 1; i <= 5; i++)
            if (p[-i] != 0xCC && p[-i] != 0x90) return 0;
        if (!VirtualProtect(p - 5, 7, PAGE_EXECUTE_READWRITE, &v)) return 0;
        *real = p + 2;                                  /* el resto de la funcion de verdad */
        p[-5] = 0xE9;
        *(DWORD *)(p - 4) = (DWORD)((BYTE *)nuestra - p);
        *(WORD *)p = 0xF9EB;                            /* jmp short -7 */
        VirtualProtect(p - 5, 7, v, &v);
        FlushInstructionCache(GetCurrentProcess(), p - 5, 7);
        return 1;
    }
    return 0;
}

/* ------------------------------------------------------------------ la cola de mensajes
 * Medido 15/12: el puntero del juego quedaba en la posicion real sin escalar (661,446 de 800x600 dibujado como
 * si fuera de 1024x768). El ejecutable (empaquetado) saca los mensajes de la cola sin pasar por la entrada de
 * user32 (los ganchos de PeekMessage no veian ni un WM_MOUSEMOVE), asi que se escala un paso mas abajo, en
 * win32u, por donde pasa todo: el juego, y su ventana despues, ya reciben la posicion de la pantalla virtual. */
typedef BOOL(WINAPI *NTCURSOR)(LPPOINT, DWORD);
static int g_paginas;                   /* cuadros web abiertos dentro del juego */
static NTCURSOR r_NtUserGetCursorPos;
static BOOL WINAPI m_NtUserGetCursorPos(LPPOINT p, DWORD modo)
{
    BOOL r = r_NtUserGetCursorPos(p, modo);
    if (r && p && g_hwnd && g_cw && g_ch) {
        HWND h = g_paginas ? WindowFromPoint(*p) : NULL;
        if (!h || GetWindow(GetAncestor(h, GA_ROOT), GW_OWNER) != g_hwnd) a_virtual(p);    /* sobre una pagina web manda la posicion de verdad */
    }
    return r;
}
typedef BOOL(WINAPI *NTPEEK)(LPMSG, HWND, UINT, UINT, UINT, UINT);
typedef BOOL(WINAPI *NTGET)(LPMSG, HWND, UINT, UINT);
static NTPEEK r_NtUserPeekMessage;
static NTGET r_NtUserGetMessage;

static void escalar(MSG *m)
{
    if (!m || !g_hwnd || m->hwnd != g_hwnd || !g_cw || !g_ch) return;
    if (m->message >= WM_MOUSEFIRST && m->message <= WM_MOUSELAST && m->message != WM_MOUSEWHEEL &&
        m->message != WM_MOUSEHWHEEL) {
        int x = (short)LOWORD(m->lParam), y = (short)HIWORD(m->lParam);
        m->lParam = MAKELPARAM((WORD)MulDiv(x, g_bbw, g_cw), (WORD)MulDiv(y, g_bbh, g_ch));
    }
    a_virtual(&m->pt);
}
/* Jugando, el juego deja de encerrar el raton y el puntero se escapaba de la ventana al mover mucho
 * (15/12). Con la ventana al frente y el puntero DENTRO del area de dibujo, se encierra ahi (como en pantalla
 * completa). Manteniendo Alt queda libre (para ir a otra ventana); en el marco no se toca (para moverla). Se
 * revisa desde la cola de mensajes del juego, que se lee todo el tiempo: sin hilos propios. */
static void encerrar(void)
{
    static DWORD ult;
    RECT c, cli, act;
    POINT o, p;
    if (!g_hwnd || !r_NtUserGetCursorPos || GetTickCount() - ult < 100) return;
    ult = GetTickCount();
    if (GetForegroundWindow() != g_hwnd || IsIconic(g_hwnd) || g_arrastrando || alt_apretado()) {
        if (g_encerrado) { g_encerrado = 0; r_ClipCursor(NULL); }
        return;
    }
    o = origen();
    r_GetClientRect(g_hwnd, &cli);
    SetRect(&c, o.x, o.y, o.x + cli.right, o.y + cli.bottom);
    if (!g_encerrado) {
        if (!r_NtUserGetCursorPos(&p, 1) || !PtInRect(&c, p)) return;   /* en el marco o afuera: libre */
        g_encerrado = 1;
    }
    if (!GetClipCursor(&act) || !EqualRect(&act, &c)) r_ClipCursor(&c);
}

/* El boton TUTORIAL: en la ventana del lobby, "cmp eax,52D0h / jne" (cshell+0x2224ec) decide si fue ese boton. Con un
 * "jmp" en vez del "jne" se lo trata como a cualquier boton sin funcion. Solo si los bytes son exactamente esos. */
static BYTE *cshell(void)                               /* el juego lo carga con otro nombre cada vez: cshXXXX.tmp */
{
    typedef BOOL(WINAPI * LISTAR)(HANDLE, HMODULE *, DWORD, DWORD *);
    LISTAR listar = (LISTAR)(void *)GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "K32EnumProcessModules");
    HMODULE m[400];
    DWORD n = 0, i;
    if (!listar || !listar(GetCurrentProcess(), m, sizeof m, &n)) return NULL;
    for (i = 0; i < n / sizeof m[0] && i < 400; i++) {
        wchar_t ruta[MAX_PATH], *b;
        if (!GetModuleFileNameW(m[i], ruta, MAX_PATH)) continue;
        b = wcsrchr(ruta, L'\\');
        if (b && !_wcsnicmp(b + 1, L"csh", 3)) return (BYTE *)m[i];
    }
    return NULL;
}
static void quitar_tutorial(void)
{
    static const BYTE antes[7] = {0x3D, 0xD0, 0x52, 0x00, 0x00, 0x75, 0x4F};
    static DWORD ult;
    BYTE *p;
    DWORD v;
    MEMORY_BASIC_INFORMATION mb;
    if (!g_sin_tutorial || GetTickCount() - ult < 1000) return;
    ult = GetTickCount();
    p = cshell();
    if (!p) return;
    p += 0x2224EC;
    if (!VirtualQuery(p, &mb, sizeof mb) || mb.State != MEM_COMMIT || (mb.Protect & (PAGE_NOACCESS | PAGE_GUARD))) return;
    if (memcmp(p, antes, sizeof antes)) return;         /* todavia sin desempaquetar, u otra version */
    if (!VirtualProtect(p + 5, 1, PAGE_EXECUTE_READWRITE, &v)) return;
    p[5] = 0xEB;
    VirtualProtect(p + 5, 1, v, &v);
    FlushInstructionCache(GetCurrentProcess(), p + 5, 1);
    g_sin_tutorial = 0;
    apuntar("boton TUTORIAL sin funcion");
}

static BOOL WINAPI m_NtUserPeekMessage(LPMSG m, HWND h, UINT a, UINT b, UINT q, UINT u)
{
    BOOL r = r_NtUserPeekMessage(m, h, a, b, q, u);
    encerrar();
    quitar_tutorial();
    if (r) escalar(m);                                  /* cada llamada llena un MSG nuevo: nunca dos veces */
    return r;
}
static BOOL WINAPI m_NtUserGetMessage(LPMSG m, HWND h, UINT a, UINT b)
{
    BOOL r = r_NtUserGetMessage(m, h, a, b);
    if (r > 0) escalar(m);
    return r;
}

/* Las de win32u son "mov eax,n / mov edx,dir / call edx / ret k" (15 bytes, medido en SysWOW64 de Windows 11):
 * se copian enteras a memoria propia (esa copia es la de verdad) y la entrada salta a la nuestra. */
static int enganchar_stub(HMODULE mod, const char *nombre, void *nuestra, void **real)
{
    BYTE *p = (BYTE *)GetProcAddress(mod, nombre), *copia;
    DWORD v;
    if (!p || p[0] != 0xB8 || p[5] != 0xBA || p[10] != 0xFF || p[11] != 0xD2 || p[12] != 0xC2) return 0;
    copia = (BYTE *)VirtualAlloc(NULL, 16, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    if (!copia) return 0;
    memcpy(copia, p, 15);
    if (!VirtualProtect(p, 5, PAGE_EXECUTE_READWRITE, &v)) return 0;
    *real = copia;
    p[0] = 0xE9;
    *(DWORD *)(p + 1) = (DWORD)((BYTE *)nuestra - (p + 5));
    VirtualProtect(p, 5, v, &v);
    FlushInstructionCache(GetCurrentProcess(), p, 5);
    return 1;
}

/* ------------------------------------------------------------------ la mira (DirectInput)
 * Medido 15/12 con 4 ventanas: cuando el juego prepara el raton con su ventana DETRAS, Acquire da "otra ventana lo
 * tiene" y el juego sale sin leer el estado inicial; cada eje queda en 2147483648 (el "sin minimo" de DirectInput) y
 * al volver el foco ese numero se suma a la mira: miraba al piso o giraba sola. En ese caso se le dice que si y se
 * le da un estado en cero. Los movimientos (GetDeviceData) no se tocan: sin el foco siguen sin llegar.
 * Dos caminos mas, vistos en el codigo del juego esa misma noche (dos ventanas mirando al piso con lo anterior puesto):
 *  - un movimiento inicial NEGATIVO lo lee sin signo y le suma 4294967296 (Wolfteam.bin+0x208e97). Pasa si se mueve
 *    el raton mientras carga el mapa. El movimiento inicial no sirve para nada: se entrega en cero.
 *  - si el foco llega o se va entre Acquire y GetDeviceState, la lectura falla y queda 2147483648. */
#define SIN_EL_FOCO ((HRESULT)0x80070005L)              /* DIERR_OTHERAPPHASPRIO */
#define PERDIDO ((HRESULT)0x8007001EL)                  /* DIERR_INPUTLOST */
#define NO_TOMADO ((HRESULT)0x8007000CL)                /* DIERR_NOTACQUIRED */
typedef HRESULT(WINAPI *TOMAR)(void *);
typedef HRESULT(WINAPI *ESTADO)(void *, DWORD, void *);
static TOMAR r_tomar[2];                                /* 0 = version A, 1 = version W */
static ESTADO r_estado[2];
static HRESULT tomar(int v, void *d)
{
    HRESULT hr = r_tomar[v](d);
    return hr == SIN_EL_FOCO ? S_OK : hr;
}
static int es_raton(void *d)
{
    typedef HRESULT(WINAPI * INFO)(void *, DWORD *);
    DWORD c[11] = {sizeof c};                           /* DIDEVCAPS: tamano, flags, tipo, ... */
    return SUCCEEDED(((INFO)(*(void ***)d)[3])(d, c)) && (c[2] & 0xFF) == 0x12;     /* DI8DEVTYPE_MOUSE */
}
static HRESULT estado(int v, void *d, DWORD n, void *p)
{
    HRESULT hr = r_estado[v](d, n, p);
    if (!p) return hr;
    if (hr == SIN_EL_FOCO || hr == PERDIDO || hr == NO_TOMADO) {
        HRESULT t = r_tomar[v](d);
        if (SUCCEEDED(t)) hr = r_estado[v](d, n, p);    /* el foco llego justo ahora */
        if (FAILED(hr)) {
            apuntar("mira: lectura inicial sin foco (%08lx), va en cero", (unsigned long)hr);
            memset(p, 0, n);
            return S_OK;
        }
    }
    if (SUCCEEDED(hr) && es_raton(d)) {
        /* el juego usa 4 bytes por eje o boton; los botones valen 0 o 0x80. Con el formato comun de DirectInput
         * (16 o 20 bytes) los tres primeros son los ejes y el resto botones. */
        LONG *e = (LONG *)p;
        DWORD k, tope = (n == 16 || n == 20) ? 3 : n / 4;
        for (k = 0; k < tope; k++)
            if (e[k] && e[k] != 0x80) {
                apuntar("mira: movimiento inicial %ld en el eje %lu, va en cero", e[k], k);
                e[k] = 0;
            }
    }
    return hr;
}
static HRESULT WINAPI m_tomarA(void *d) { return tomar(0, d); }
static HRESULT WINAPI m_tomarW(void *d) { return tomar(1, d); }
static HRESULT WINAPI m_estadoA(void *d, DWORD n, void *p) { return estado(0, d, n, p); }
static HRESULT WINAPI m_estadoW(void *d, DWORD n, void *p) { return estado(1, d, n, p); }

static void cambiar_vtable(void **vt, int i, void *nuevo, void **viejo);

static void enganchar_mira(void)
{
    static const GUID iid[2] = {{0xBF798030, 0x483A, 0x4DA2, {0xAA, 0x99, 0x5D, 0x64, 0xED, 0x36, 0x97, 0x00}},
                                {0xBF798031, 0x483A, 0x4DA2, {0xAA, 0x99, 0x5D, 0x64, 0xED, 0x36, 0x97, 0x00}}};
    static const GUID raton = {0x6F1D2B60, 0xD5A0, 0x11CF, {0xBF, 0xC7, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00}};
    static void *const nuevas[2][2] = {{(void *)m_tomarA, (void *)m_estadoA}, {(void *)m_tomarW, (void *)m_estadoW}};
    typedef HRESULT(WINAPI * CREARDI)(HINSTANCE, DWORD, const GUID *, void **, void *);
    typedef HRESULT(WINAPI * CREARAP)(void *, const GUID *, void **, void *);
    typedef ULONG(WINAPI * SOLTAR)(void *);
    HMODULE m = LoadLibraryW(L"dinput8.dll");
    CREARDI crear = m ? (CREARDI)(void *)GetProcAddress(m, "DirectInput8Create") : NULL;
    int v, n = 0;
    for (v = 0; v < 2 && crear; v++) {
        void *di = NULL, *ap = NULL;
        if (FAILED(crear(g_yo, 0x0800, &iid[v], &di, NULL)) || !di) continue;
        if (SUCCEEDED(((CREARAP)(*(void ***)di)[3])(di, &raton, &ap, NULL)) && ap) {
            cambiar_vtable(*(void ***)ap, 7, nuevas[v][0], (void **)&r_tomar[v]);     /* Acquire */
            cambiar_vtable(*(void ***)ap, 9, nuevas[v][1], (void **)&r_estado[v]);    /* GetDeviceState */
            if (r_tomar[v] && r_estado[v]) n++;
            ((SOLTAR)(*(void ***)ap)[2])(ap);
        }
        ((SOLTAR)(*(void ***)di)[2])(di);
    }
    apuntar("mira: %d de 2 versiones de DirectInput enganchadas", n);
}

static void enganchar_todo(void)
{
    static int hecho;
    HMODULE u = GetModuleHandleW(L"user32.dll");
    int n = 0;
    if (hecho || !u) return;
    hecho = 1;
#define E(f) n += enganchar(u, #f, (void *)m_##f, (void **)&r_##f) ? 1 : (apuntar("no se pudo enganchar %s", #f), 0)
    E(SetCursorPos); E(ClipCursor); E(GetCursorInfo); E(GetWindowRect); E(GetClientRect); E(ShowWindow);
    {
        HMODULE w = GetModuleHandleW(L"win32u.dll");
        int a = w && enganchar_stub(w, "NtUserPeekMessage", (void *)m_NtUserPeekMessage, (void **)&r_NtUserPeekMessage);
        int b = w && enganchar_stub(w, "NtUserGetMessage", (void *)m_NtUserGetMessage, (void **)&r_NtUserGetMessage);
        int c = w && enganchar_stub(w, "NtUserGetCursorPos", (void *)m_NtUserGetCursorPos, (void **)&r_NtUserGetCursorPos);
        n += a + b + c;
        if (!a || !b || !c) apuntar("no se pudo enganchar win32u (%d %d %d)", a, b, c);
    }
#undef E
    /* Las que no se pudieron enganchar se llaman directo. */
    if (!r_SetCursorPos) r_SetCursorPos = SetCursorPos;
    if (!r_ClipCursor) r_ClipCursor = ClipCursor;
    if (!r_GetCursorInfo) r_GetCursorInfo = GetCursorInfo;
    if (!r_GetWindowRect) r_GetWindowRect = GetWindowRect;
    if (!r_GetClientRect) r_GetClientRect = GetClientRect;
    if (!r_ShowWindow) r_ShowWindow = ShowWindow;
    apuntar("raton y ventana: %d de 9 funciones enganchadas", n);
    enganchar_mira();
}

/* ------------------------------------------------------------------ la ventana */
static DWORD estilo_nuestro(void)
{
    return cfg.marco ? (WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_VISIBLE | WS_CLIPSIBLINGS)
                     : (WS_POPUP | WS_VISIBLE | WS_CLIPSIBLINGS);
}

static void acomodar(int mover)
{
    RECT r, cli;
    DWORD est = estilo_nuestro(), ex;
    int w, h, x, y;
    if (!g_hwnd) return;
    if (!mover && IsIconic(g_hwnd)) return;             /* minimizada: al restaurarla vuelve a su lugar y tamano */
    g_cw = cfg.ancho > 0 ? cfg.ancho : g_bbw;
    g_ch = cfg.alto > 0 ? cfg.alto : g_bbh;
    ex = (DWORD)GetWindowLongW(g_hwnd, GWL_EXSTYLE) & ~(DWORD)WS_EX_TOPMOST;
    SetRect(&r, 0, 0, g_cw, g_ch);
    AdjustWindowRectEx(&r, est, FALSE, ex);
    w = r.right - r.left; h = r.bottom - r.top;
    r_GetWindowRect(g_hwnd, &r);
    if (mover || r.left < -10000) {
        RECT area;
        SystemParametersInfoW(SPI_GETWORKAREA, 0, &area, 0);
        x = cfg.x >= 0 ? cfg.x : area.left + (area.right - area.left - w) / 2;
        y = cfg.y >= 0 ? cfg.y : area.top + (area.bottom - area.top - h) / 2;
    } else { x = r.left; y = r.top; }
    InterlockedExchange(&g_ajustando, 1);
    SetWindowLongW(g_hwnd, GWL_STYLE, (LONG)est);
    SetWindowLongW(g_hwnd, GWL_EXSTYLE, (LONG)ex);
    SetWindowPos(g_hwnd, HWND_NOTOPMOST, x, y, w, h, SWP_FRAMECHANGED | SWP_SHOWWINDOW | SWP_NOACTIVATE);
    r_GetClientRect(g_hwnd, &cli);                      /* por si Windows calculo mal el borde */
    if (cli.right != g_cw || cli.bottom != g_ch)
        SetWindowPos(g_hwnd, NULL, x, y, w + g_cw - cli.right, h + g_ch - cli.bottom, SWP_NOZORDER | SWP_NOACTIVATE);
    InterlockedExchange(&g_ajustando, 0);
}

/* ------------------------------------------------------------------ las paginas web del juego
 * Son ventanas sueltas, con la del juego de duena (AtlAxWin100), con el Internet Explorer de Windows. El juego las coloca en las medidas de su imagen
 * (1024x768); en una ventana de 800x600 quedaban corridas, grandes y tapando la X (medido 15/12 con RANK). */
typedef HRESULT(WINAPI *NAVEGAR)(void *, VARIANT *, VARIANT *, VARIANT *, VARIANT *, VARIANT *);
static NAVEGAR r_navegar;
static HRESULT WINAPI m_navegar(void *yo, VARIANT *url, VARIANT *a, VARIANT *b, VARIANT *c, VARIANT *d)
{
    if (url && url->vt == VT_BSTR && url->bstrVal && g_ranking[0] && wcsstr(url->bstrVal, L"://wolfrank.")) {
        typedef BSTR(WINAPI * CREARBSTR)(const OLECHAR *);
        typedef void(WINAPI * SOLTARBSTR)(BSTR);
        HMODULE o = GetModuleHandleW(L"oleaut32.dll");
        CREARBSTR crear = o ? (CREARBSTR)(void *)GetProcAddress(o, "SysAllocString") : NULL;
        SOLTARBSTR soltar = o ? (SOLTARBSTR)(void *)GetProcAddress(o, "SysFreeString") : NULL;
        if (crear && soltar) {
            VARIANT v;
            HRESULT hr;
            memset(&v, 0, sizeof v);
            v.vt = VT_BSTR;
            v.bstrVal = crear(g_ranking);
            hr = r_navegar(yo, &v, a, b, c, d);
            soltar(v.bstrVal);
            apuntar("ranking: pagina local (%08lx)", (unsigned long)hr);
            return hr;
        }
    }
    return r_navegar(yo, url, a, b, c, d);
}
static void enganchar_paginas(void)
{
    static const GUID clase = {0x8856F961, 0x340A, 0x11D0, {0xA9, 0x6B, 0x00, 0xC0, 0x4F, 0xD7, 0x05, 0xA2}};
    static const GUID iid = {0xD30C1661, 0xCDAF, 0x11D0, {0x8A, 0x3E, 0x00, 0xC0, 0x4F, 0xC9, 0xE2, 0x6E}};  /* IWebBrowser2 */
    typedef HRESULT(WINAPI * CREARCOM)(const GUID *, void *, DWORD, const GUID *, void **);
    HMODULE o = GetModuleHandleW(L"ole32.dll");
    CREARCOM crear = o ? (CREARCOM)(void *)GetProcAddress(o, "CoCreateInstance") : NULL;
    void *w = NULL;
    if (r_navegar || !g_ranking[0] || !crear) return;
    {                                                   /* ATL lo prepara recien al crear el cuadro: un paso tarde */
        HRESULT(WINAPI * preparar)(void *) = (HRESULT(WINAPI *)(void *))(void *)GetProcAddress(o, "OleInitialize");
        if (preparar) preparar(NULL);
    }
    if (FAILED(crear(&clase, NULL, 1, &iid, &w)) || !w) { apuntar("ranking: sin Internet Explorer"); return; }
    cambiar_vtable(*(void ***)w, 52, (void *)m_navegar, (void **)&r_navegar);       /* Navigate2 */
    ((ULONG(WINAPI *)(void *))(*(void ***)w)[2])(w);
}
static int es_pagina(HWND h)
{
    wchar_t clase[32];
    return GetClassNameW(h, clase, 32) && !_wcsnicmp(clase, L"AtlAxWin", 8);
}
/* Aviso de Windows ANTES de crear cada ventana de este hilo: ahi todavia se le puede cambiar el lugar y el tamano. */
static LRESULT CALLBACK al_crear(int codigo, WPARAM wp, LPARAM lp)
{
    if (codigo == HCBT_CREATEWND && g_hwnd && es_pagina((HWND)wp)) {
        CREATESTRUCTW *c = ((CBT_CREATEWNDW *)lp)->lpcs;
        if (c->hwndParent == g_hwnd && g_bbw && g_bbh) {
            POINT p = {c->x, c->y};
            a_real(&p);
            c->x = p.x; c->y = p.y;
            c->cx = MulDiv(c->cx, g_cw, g_bbw); c->cy = MulDiv(c->cy, g_ch, g_bbh);
            g_paginas++;
            enganchar_paginas();                        /* antes de que el juego le diga a donde ir */
            apuntar("pagina web en %d,%d de %dx%d", c->x, c->y, c->cx, c->cy);
        }
    } else if (codigo == HCBT_DESTROYWND && g_paginas && es_pagina((HWND)wp)) g_paginas--;
    return CallNextHookEx(NULL, codigo, wp, lp);
}

static LRESULT CALLBACK nuestra_proc(HWND h, UINT m, WPARAM wp, LPARAM lp)
{
    switch (m) {
    case WM_ENTERSIZEMOVE: g_arrastrando = 1; break;
    case WM_EXITSIZEMOVE: g_arrastrando = 0; break;
    case WM_WINDOWPOSCHANGING:
        /* 0x8000 = SWP_STATECHANGED: minimizar o restaurar. Eso es del usuario y se deja pasar; si no, quedaba una
         * barrita de 160x28 en la pantalla y al restaurarla seguia de ese tamano (medido el 15/12). */
        if (!g_ajustando && !(((WINDOWPOS *)lp)->flags & 0x8000) && !IsIconic(h)) {
            /* el juego no cambia tamano ni la pone encima de todo */
            WINDOWPOS *w = (WINDOWPOS *)lp;
            RECT r;
            r_GetWindowRect(h, &r);
            w->cx = r.right - r.left; w->cy = r.bottom - r.top;
            if (!g_arrastrando) w->flags |= SWP_NOMOVE;
            if (w->hwndInsertAfter == HWND_TOPMOST) w->hwndInsertAfter = HWND_NOTOPMOST;
        }
        break;
    case WM_STYLECHANGING:
        if (!g_ajustando) {
            STYLESTRUCT *s = (STYLESTRUCT *)lp;
            if (wp == (WPARAM)GWL_STYLE) s->styleNew = estilo_nuestro() | (s->styleOld & WS_MINIMIZE);
            else if (wp == (WPARAM)GWL_EXSTYLE) s->styleNew &= ~(DWORD)WS_EX_TOPMOST;
        }
        break;
    case WM_ACTIVATEAPP:
        if (!wp && cfg.siempre_activo) return 0;        /* sin el foco sigue andando (varias cuentas) */
        break;
    }
    return CallWindowProcW(g_proc, h, m, wp, lp);
}

static void tomar_ventana(HWND h)
{
    if (!h || h == g_hwnd) return;
    g_hwnd = h;
    g_proc = (WNDPROC)SetWindowLongPtrW(h, GWLP_WNDPROC, (LONG_PTR)nuestra_proc);
    SetWindowsHookExW(WH_CBT, al_crear, NULL, GetWindowThreadProcessId(h, NULL));
    apuntar("ventana del juego %p tomada", (void *)h);
}

/* ------------------------------------------------------------------ Direct3D */
static void en_ventana(D3DPRESENT_PARAMETERS *pp, const char *quien)
{
    apuntar("%s: el juego pide %ux%u %s", quien, pp->BackBufferWidth, pp->BackBufferHeight,
            pp->Windowed ? "en ventana" : "pantalla completa");
    if (pp->BackBufferWidth && pp->BackBufferHeight) { g_bbw = pp->BackBufferWidth; g_bbh = pp->BackBufferHeight; }
    pp->Windowed = TRUE;
    pp->FullScreen_RefreshRateInHz = 0;
    pp->BackBufferFormat = D3DFMT_UNKNOWN;              /* el del escritorio */
    pp->SwapEffect = D3DSWAPEFFECT_DISCARD;
    pp->BackBufferCount = 1;
}

typedef HRESULT(WINAPI *RESET)(IDirect3DDevice9 *, D3DPRESENT_PARAMETERS *);
typedef HRESULT(WINAPI *CREARDEV)(IDirect3D9 *, UINT, D3DDEVTYPE, HWND, DWORD, D3DPRESENT_PARAMETERS *, IDirect3DDevice9 **);
static RESET g_reset;
static CREARDEV g_creardev;

static void cambiar_vtable(void **vt, int i, void *nuevo, void **viejo)
{
    DWORD v;
    if (vt[i] == nuevo) return;
    if (!VirtualProtect(&vt[i], sizeof(void *), PAGE_READWRITE, &v)) return;
    if (!*viejo) *viejo = vt[i];
    vt[i] = nuevo;
    VirtualProtect(&vt[i], sizeof(void *), v, &v);
}

static HRESULT WINAPI m_Reset(IDirect3DDevice9 *d, D3DPRESENT_PARAMETERS *pp)
{
    HRESULT hr;
    if (pp) en_ventana(pp, "Reset");
    hr = g_reset(d, pp);
    apuntar("Reset -> %08lx (imagen %dx%d, ventana %dx%d)", hr, g_bbw, g_bbh, cfg.ancho, cfg.alto);
    acomodar(0);
    return hr;
}

static HRESULT WINAPI m_CreateDevice(IDirect3D9 *d3d, UINT ad, D3DDEVTYPE t, HWND foco, DWORD fl,
                                     D3DPRESENT_PARAMETERS *pp, IDirect3DDevice9 **dev)
{
    HRESULT hr;
    HWND w = pp && pp->hDeviceWindow ? pp->hDeviceWindow : foco;
    static int primera = 1;
    if (pp) en_ventana(pp, "CreateDevice");
    tomar_ventana(w);
    hr = g_creardev(d3d, ad, t, foco, fl, pp, dev);
    apuntar("CreateDevice -> %08lx", hr);
    if (SUCCEEDED(hr) && dev && *dev)
        cambiar_vtable(*(void ***)*dev, 16, (void *)m_Reset, (void **)&g_reset);
    acomodar(primera);
    primera = 0;
    return hr;
}

IDirect3D9 *WINAPI Direct3DCreate9(UINT version)
{
    IDirect3D9 *d = g_crear ? g_crear(version) : NULL;
    if (d && cfg.ventana) {
        enganchar_todo();
        cambiar_vtable(*(void ***)d, 16, (void *)m_CreateDevice, (void **)&g_creardev);
    }
    return d;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD motivo, LPVOID r)
{
    (void)r;
    if (motivo == DLL_PROCESS_ATTACH) {
        wchar_t sys[MAX_PATH], *b;
        unsigned i;
        g_yo = h;
        DisableThreadLibraryCalls(h);
        GetModuleFileNameW(h, g_dir, MAX_PATH);
        b = wcsrchr(g_dir, L'\\');
        if (b) *b = 0;
        GetWindowsDirectoryW(g_windir, MAX_PATH);
        GetSystemDirectoryW(sys, MAX_PATH);             /* en 32 bits sobre 64, Windows lo lleva a SysWOW64 */
        wcscat(sys, L"\\d3d9.dll");
        g_real = LoadLibraryW(sys);
        if (!g_real) return FALSE;
        g_crear = (CREAR9)GetProcAddress(g_real, "Direct3DCreate9");
        for (i = 0; i < NREAL; i++) g_fn[i] = GetProcAddress(g_real, NOMBRES[i]);
        leer_cfg();
        apuntar("wolf_d3d9 cargado: ventana=%d %dx%d marco=%d siempre_activo=%d", cfg.ventana, cfg.ancho, cfg.alto,
                cfg.marco, cfg.siempre_activo);
    }
    return TRUE;
}
