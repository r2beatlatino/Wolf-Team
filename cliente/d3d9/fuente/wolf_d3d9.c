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
 *   3. "Pantalla virtual" para el codigo del JUEGO (no para Windows ni Direct3D): su ventana es una pantalla
 *      del tamano de su imagen que empieza en 0,0. Se traducen el cursor (GetCursorPos, SetCursorPos,
 *      ClipCursor, GetCursorInfo), los rectangulos de su ventana (GetWindowRect, GetClientRect,
 *      ScreenToClient, ClientToScreen, MapWindowPoints) y los mensajes del raton.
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
}

/* ------------------------------------------------------------------ estado de la ventana */
static HWND g_hwnd;
static WNDPROC g_proc;
static int g_bbw = 1024, g_bbh = 768;  /* lo que dibuja el juego (su "pantalla") */
static int g_cw = 1024, g_ch = 768;    /* area de la ventana */
static volatile LONG g_ajustando;
static int g_arrastrando;

/* Funciones de verdad (antes de engancharlas). */
static BOOL(WINAPI *r_GetCursorPos)(LPPOINT);
static BOOL(WINAPI *r_SetCursorPos)(int, int);
static BOOL(WINAPI *r_ClipCursor)(const RECT *);
static BOOL(WINAPI *r_GetCursorInfo)(PCURSORINFO);
static BOOL(WINAPI *r_GetWindowRect)(HWND, LPRECT);
static BOOL(WINAPI *r_GetClientRect)(HWND, LPRECT);
static BOOL(WINAPI *r_ScreenToClient)(HWND, LPPOINT);
static BOOL(WINAPI *r_ClientToScreen)(HWND, LPPOINT);
static int(WINAPI *r_MapWindowPoints)(HWND, HWND, LPPOINT, UINT);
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
    r_ClientToScreen(g_hwnd, &c);
    return c;
}
static void a_virtual(POINT *p)    /* pantalla de verdad -> pantalla del juego */
{
    POINT c = origen();
    p->x = MulDiv(p->x - c.x, g_bbw, g_cw);
    p->y = MulDiv(p->y - c.y, g_bbh, g_ch);
}
static void a_real(POINT *p)       /* pantalla del juego -> pantalla de verdad */
{
    POINT c = origen();
    p->x = c.x + MulDiv(p->x, g_cw, g_bbw);
    p->y = c.y + MulDiv(p->y, g_ch, g_bbh);
}

/* ------------------------------------------------------------------ ganchos de user32 */
static BOOL WINAPI m_GetCursorPos(LPPOINT p)
{
    BOOL r = r_GetCursorPos(p);
    if (r && p && DEL_JUEGO) a_virtual(p);
    return r;
}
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
static BOOL WINAPI m_ClipCursor(const RECT *r)
{
    if (r && DEL_JUEGO) {
        RECT c, cli;
        POINT a = {r->left, r->top}, b = {r->right, r->bottom}, o;
        if (GetForegroundWindow() != g_hwnd) return r_ClipCursor(NULL);
        a_real(&a); a_real(&b);
        o = origen();
        r_GetClientRect(g_hwnd, &cli);
        c.left = max(a.x, o.x); c.top = max(a.y, o.y);
        c.right = min(b.x, o.x + cli.right); c.bottom = min(b.y, o.y + cli.bottom);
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
    if (h == g_hwnd && r && DEL_JUEGO) { SetRect(r, 0, 0, g_bbw, g_bbh); return TRUE; }
    return r_GetWindowRect(h, r);
}
static BOOL WINAPI m_GetClientRect(HWND h, LPRECT r)
{
    if (h == g_hwnd && r && DEL_JUEGO) { SetRect(r, 0, 0, g_bbw, g_bbh); return TRUE; }
    return r_GetClientRect(h, r);
}
static BOOL WINAPI m_ScreenToClient(HWND h, LPPOINT p)
{
    if (h == g_hwnd && DEL_JUEGO) return TRUE;          /* en la pantalla virtual, ventana = pantalla */
    return r_ScreenToClient(h, p);
}
static BOOL WINAPI m_ClientToScreen(HWND h, LPPOINT p)
{
    if (h == g_hwnd && DEL_JUEGO) return TRUE;
    return r_ClientToScreen(h, p);
}
static int WINAPI m_MapWindowPoints(HWND de, HWND a, LPPOINT p, UINT n)
{
    if (g_hwnd && (de == g_hwnd || a == g_hwnd) && (!de || !a || de == a || de == GetDesktopWindow()
        || a == GetDesktopWindow()) && DEL_JUEGO)
        return 0;
    return r_MapWindowPoints(de, a, p, n);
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

static void enganchar_todo(void)
{
    static int hecho;
    HMODULE u = GetModuleHandleW(L"user32.dll");
    int n = 0;
    if (hecho || !u) return;
    hecho = 1;
#define E(f) n += enganchar(u, #f, (void *)m_##f, (void **)&r_##f) ? 1 : (apuntar("no se pudo enganchar %s", #f), 0)
    E(GetCursorPos); E(SetCursorPos); E(ClipCursor); E(GetCursorInfo); E(GetWindowRect); E(GetClientRect);
    E(ScreenToClient); E(ClientToScreen); E(MapWindowPoints); E(ShowWindow);
#undef E
    /* Las que no se pudieron enganchar se llaman directo. */
    if (!r_GetCursorPos) r_GetCursorPos = GetCursorPos;
    if (!r_SetCursorPos) r_SetCursorPos = SetCursorPos;
    if (!r_ClipCursor) r_ClipCursor = ClipCursor;
    if (!r_GetCursorInfo) r_GetCursorInfo = GetCursorInfo;
    if (!r_GetWindowRect) r_GetWindowRect = GetWindowRect;
    if (!r_GetClientRect) r_GetClientRect = GetClientRect;
    if (!r_ScreenToClient) r_ScreenToClient = ScreenToClient;
    if (!r_ClientToScreen) r_ClientToScreen = ClientToScreen;
    if (!r_MapWindowPoints) r_MapWindowPoints = MapWindowPoints;
    if (!r_ShowWindow) r_ShowWindow = ShowWindow;
    apuntar("raton y ventana: %d de 10 funciones enganchadas", n);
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

static LRESULT CALLBACK nuestra_proc(HWND h, UINT m, WPARAM wp, LPARAM lp)
{
    switch (m) {
    case WM_ENTERSIZEMOVE: g_arrastrando = 1; break;
    case WM_EXITSIZEMOVE: g_arrastrando = 0; break;
    case WM_WINDOWPOSCHANGING:
        if (!g_ajustando) {                             /* el juego no cambia tamano ni la pone encima de todo */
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
            if (wp == (WPARAM)GWL_STYLE) s->styleNew = estilo_nuestro();
            else if (wp == (WPARAM)GWL_EXSTYLE) s->styleNew &= ~(DWORD)WS_EX_TOPMOST;
        }
        break;
    case WM_ACTIVATEAPP:
        if (!wp && cfg.siempre_activo) return 0;        /* sin el foco sigue andando (varias cuentas) */
        break;
    default:
        if (m >= WM_MOUSEFIRST && m <= WM_MOUSELAST && m != WM_MOUSEWHEEL && m != WM_MOUSEHWHEEL && g_cw && g_ch) {
            int x = (short)LOWORD(lp), y = (short)HIWORD(lp);
            lp = MAKELPARAM((WORD)MulDiv(x, g_bbw, g_cw), (WORD)MulDiv(y, g_bbh, g_ch));
        }
    }
    return CallWindowProcW(g_proc, h, m, wp, lp);
}

static void tomar_ventana(HWND h)
{
    if (!h || h == g_hwnd) return;
    g_hwnd = h;
    g_proc = (WNDPROC)SetWindowLongPtrW(h, GWLP_WNDPROC, (LONG_PTR)nuestra_proc);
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
