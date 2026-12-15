/* Prueba de la mira: con nuestro d3d9.dll cargado y la ventana mas chica que la imagen, ¿DirectInput informa el
 * movimiento de verdad? Mueve el raton de a 3 pixeles (ida y vuelta, termina donde empezo) y suma lo que informa.
 * Uso: prueba_mira.exe (con el d3d9.dll a probar en la misma carpeta). Sale 0 si esta bien. No necesita el juego. */
#define WIN32_LEAN_AND_MEAN
#define DIRECTINPUT_VERSION 0x0800
#define CINTERFACE
#ifndef COBJMACROS
#define COBJMACROS
#endif
#define INITGUID
#include <windows.h>
#include <d3d9.h>
#include <dinput.h>
#include <stdio.h>
#include <stdlib.h>

typedef HRESULT(WINAPI *DICREAR)(HINSTANCE, DWORD, REFIID, LPVOID *, LPUNKNOWN);
typedef IDirect3D9 *(WINAPI *D3DCREAR)(UINT);

static void mensajes(DWORD ms)
{
    DWORD t = GetTickCount();
    MSG m;
    do {
        while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) DispatchMessageW(&m);
        Sleep(1);
    } while (GetTickCount() - t < ms);
}

int main(void)
{
    WNDCLASSW c = {0};
    HWND w;
    IDirect3D9 *d;
    IDirect3DDevice9 *dev = NULL;
    D3DPRESENT_PARAMETERS pp = {0};
    IDirectInput8W *di = NULL;
    IDirectInputDevice8W *raton = NULL;
    DIMOUSESTATE e;
    HMODULE dll, dil;
    POINT p;
    IDirectInputDevice8W *detras = NULL;
    DIDEVICEOBJECTDATA dat[8];
    DWORD n = 8;
    HRESULT a, b;
    int i, mal = 0;
    SetEnvironmentVariableA("WT_VENTANA", "1"); SetEnvironmentVariableA("WT_ANCHO", "640");
    SetEnvironmentVariableA("WT_ALTO", "480"); SetEnvironmentVariableA("WT_X", "0"); SetEnvironmentVariableA("WT_Y", "0");
    dll = LoadLibraryW(L".\\d3d9.dll");
    dil = LoadLibraryW(L"dinput8.dll");
    if (!dll || !dil) { printf("falta un dll\n"); return 2; }
    c.lpfnWndProc = DefWindowProcW; c.hInstance = GetModuleHandleW(NULL); c.lpszClassName = L"PruebaMira";
    RegisterClassW(&c);
    w = CreateWindowExW(WS_EX_NOACTIVATE, c.lpszClassName, L"Prueba de la mira", WS_POPUP, 0, 0, 640, 480, NULL, NULL, c.hInstance, NULL);
    d = ((D3DCREAR)(void *)GetProcAddress(dll, "Direct3DCreate9"))(D3D_SDK_VERSION);
    pp.BackBufferWidth = 1152; pp.BackBufferHeight = 870; pp.BackBufferFormat = D3DFMT_X8R8G8B8;
    pp.SwapEffect = D3DSWAPEFFECT_DISCARD; pp.hDeviceWindow = w; pp.BackBufferCount = 1;
    if (!d || FAILED(IDirect3D9_CreateDevice(d, 0, D3DDEVTYPE_HAL, w, D3DCREATE_SOFTWARE_VERTEXPROCESSING, &pp, &dev))) {
        printf("sin Direct3D\n"); return 2;
    }
    ((DICREAR)(void *)GetProcAddress(dil, "DirectInput8Create"))(c.hInstance, DIRECTINPUT_VERSION, &IID_IDirectInput8W, (void **)&di, NULL);
    if (!di || FAILED(IDirectInput8_CreateDevice(di, &GUID_SysMouse, &raton, NULL))) { printf("sin raton\n"); return 2; }
    IDirectInputDevice8_SetDataFormat(raton, &c_dfDIMouse);
    IDirectInputDevice8_SetCooperativeLevel(raton, w, DISCL_BACKGROUND | DISCL_NONEXCLUSIVE);
    printf("tomar el raton: %08lx\n", IDirectInputDevice8_Acquire(raton));
    mensajes(400);
    GetCursorPos(&p);
    printf("puntero, segun el juego: %ld,%ld\n", p.x, p.y);
    IDirectInputDevice8_GetDeviceState(raton, sizeof e, &e);
    for (i = 0; i < 10; i++) {
        INPUT in = {0};
        int paso = i & 1 ? -3 : 3;
        in.type = INPUT_MOUSE; in.mi.dx = paso; in.mi.dy = paso; in.mi.dwFlags = MOUSEEVENTF_MOVE;
        SendInput(1, &in, sizeof in);
        mensajes(30);
        IDirectInputDevice8_GetDeviceState(raton, sizeof e, &e);
        printf("movi %+d,%+d -> la mira recibe %+ld,%+ld\n", paso, paso, e.lX, e.lY);
        if (labs(e.lX) > 12 || labs(e.lY) > 12 || e.lX * paso < 0 || e.lY * paso < 0) mal++;
    }
    IDirectInputDevice8_Unacquire(raton);

    /* Como el juego (solo con la ventana al frente), pero con la ventana DETRAS: tiene que empezar en cero y no
     * recibir movimientos. Antes Acquire daba 80070005 y el eje quedaba en 2147483648. */
    IDirectInput8_CreateDevice(di, &GUID_SysMouse, &detras, NULL);
    IDirectInputDevice8_SetDataFormat(detras, &c_dfDIMouse);
    IDirectInputDevice8_SetCooperativeLevel(detras, w, DISCL_FOREGROUND | DISCL_NONEXCLUSIVE);
    memset(&e, 0x80, sizeof e);
    a = IDirectInputDevice8_Acquire(detras);
    b = IDirectInputDevice8_GetDeviceState(detras, sizeof e, &e);
    printf("ventana detras: tomar %08lx, estado %08lx, ejes %ld,%ld\n", a, b, e.lX, e.lY);
    if (GetForegroundWindow() == w) { printf("la ventana de prueba quedo al frente: no sirve\n"); mal++; }
    if (a != DI_OK || b != DI_OK || e.lX || e.lY) mal++;
    if (SUCCEEDED(IDirectInputDevice8_GetDeviceData(detras, sizeof dat[0], dat, &n, 0))) {
        printf("recibe movimientos estando detras\n"); mal++;
    }
    DestroyWindow(w);
    printf("RESULTADO: %s\n", mal ? "MAL - la mira se mueve sola" : "OK - la mira");
    return mal != 0;
}
