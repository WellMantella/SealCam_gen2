#version 300 es
precision highp float;
precision highp usampler2D;

uniform usampler2D u_raw;      // (2944, 1088), R8
uniform vec2 u_outputSize;     // (1456, 1088)

in vec2 v_texcoord;
out uint fragColor;            // выход — 16-битный пиксель

void main() {
    // Преобразуем нормализованные координаты [0,1] в целочисленные
    ivec2 outPos = ivec2(v_texcoord * u_outputSize);
    int x = outPos.x;  // 0 .. 1455
    int y = outPos.y;  // 0 .. 1087

    // Защита от выхода за границы
    if (x >= 1456 || y >= 1088) {
        fragColor = 0u;
        return;
    }

    // Адреса двух байтов для пикселя x
    int byte0 = 2 * x;     // младший байт
    int byte1 = 2 * x + 1; // старший байт

    // Чтение байтов из текстуры (ширина = 2944)
    uint b0 = texelFetch(u_raw, ivec2(byte0, y), 0).r;
    uint b1 = texelFetch(u_raw, ivec2(byte1, y), 0).r;

    // Сборка little-endian uint16
    uint pixel = b0 | (b1 << 8u);

    fragColor = pixel;
}