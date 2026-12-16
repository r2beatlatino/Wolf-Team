/* Prueba de las paginas web del juego con nuestro d3d9.dll: como hace el juego, crea un AtlAxWin100 con el Internet
 * Explorer de Windows en las medidas de la imagen (1024x768, ventana de 800x600) y lo manda a "wolfrank." (dominio .invalid: si
 * el cambio falla no sale a internet).
 * Con WT_RANKING puesta tiene que quedar a escala y abrir esa pagina.
 * Uso: prueba_paginas.exe, con el d3d9.dll a probar y un atl100.dll al lado. Sale 0 si esta bien. */
#define WIN32_LEAN_AND_MEAN
#define INITGUID
#include <windows.h>
#include <d3d9.h>
#include <ole2.h>
#include <exdisp.h>
#include <oleauto.h>
#include <stdio.h>

int main(void)
{
    static const GUID iid = {0xD30C1661, 0xCDAF, 0x11D0, {0x8A, 0x3E, 0x00, 0xC0, 0x4F, 0xC9, 0xE2, 0x6E}};
    const wchar_t *local = L"about:blank#local";
    WNDCLASSW c = {0};
    D3DPRESENT_PARAMETERS pp = {0};
    IDirect3DDevice9 *dev = NULL;
    IDirect3D9 *d3d;
    HMODULE atl, dll;
    HWND w, hija;
    RECT r;
    IUnknown *u = NULL;
    IWebBrowser2 *web = NULL;
    VARIANT url, nada;
    BSTR donde = NULL;
    MSG m;
    DWORD t;
    int mal = 0;
    POINT o = {0, 0};
    SetEnvironmentVariableW(L"WT_RANKING", local);
    SetEnvironmentVariableW(L"WT_VENTANA", L"1");
    SetEnvironmentVariableW(L"WT_ANCHO", L"800");
    SetEnvironmentVariableW(L"WT_ALTO", L"600");
    OleInitialize(NULL);
    dll = LoadLibraryW(L"d3d9.dll");
    atl = LoadLibraryW(L"atl100.dll");
    if (!dll || !atl) { printf("falta d3d9.dll o atl100.dll\n"); return 2; }
    ((BOOL(WINAPI *)(void))(void *)GetProcAddress(atl, "AtlAxWinInit"))();
    c.lpfnWndProc = DefWindowProcW; c.hInstance = GetModuleHandleW(NULL); c.lpszClassName = L"prueba_paginas";
    RegisterClassW(&c);
    w = CreateWindowW(c.lpszClassName, L"prueba", WS_POPUP | WS_VISIBLE, 0, 0, 1024, 768, NULL, NULL, c.hInstance, NULL);
    d3d = ((IDirect3D9 * (WINAPI *)(UINT))(void *)GetProcAddress(dll, "Direct3DCreate9"))(D3D_SDK_VERSION);
    pp.BackBufferWidth = 1024; pp.BackBufferHeight = 768; pp.BackBufferFormat = D3DFMT_X8R8G8B8;
    pp.SwapEffect = D3DSWAPEFFECT_DISCARD; pp.hDeviceWindow = w;
    if (FAILED(IDirect3D9_CreateDevice(d3d, 0, D3DDEVTYPE_HAL, w, D3DCREATE_SOFTWARE_VERTEXPROCESSING, &pp, &dev))) return 2;
    ClientToScreen(w, &o);
    hija = CreateWindowExW(0, L"AtlAxWin100", L"Shell.Explorer.2", 0x90C80000, o.x + 240, o.y + 180, 546, 409, w, NULL, NULL, NULL);
    GetWindowRect(hija, &r);
    MapWindowPoints(NULL, w, (POINT *)&r, 2);
    printf("cuadro web: %ld,%ld %ldx%ld (esperado 188,141 427x320)\n", r.left, r.top, r.right - r.left, r.bottom - r.top);
    if (abs(r.left - 188) > 1 || abs(r.top - 141) > 1 || abs(r.right - r.left - 427) > 1 || abs(r.bottom - r.top - 320) > 1) mal++;
    ((HRESULT(WINAPI *)(HWND, IUnknown **))(void *)GetProcAddress(atl, "AtlAxGetControl"))(hija, &u);
    if (!u || FAILED(u->lpVtbl->QueryInterface(u, &iid, (void **)&web))) { printf("sin navegador\n"); return 2; }
    VariantInit(&url); VariantInit(&nada);
    url.vt = VT_BSTR; url.bstrVal = SysAllocString(L"http://wolfrank.invalid/Default.aspx?id=0&pride=0");
    web->lpVtbl->Navigate2(web, &url, &nada, &nada, &nada, &nada);
    for (t = GetTickCount(); GetTickCount() - t < 3000;) {
        while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); }
        Sleep(5);
    }
    web->lpVtbl->get_LocationURL(web, &donde);
    printf("pagina abierta: %ls\n", donde ? donde : L"(nada)");
    if (!donde || wcscmp(donde, local)) mal++;
    DestroyWindow(w);
    printf("RESULTADO: %s\n", mal ? "MAL - paginas" : "OK - paginas");
    return mal != 0;
}
