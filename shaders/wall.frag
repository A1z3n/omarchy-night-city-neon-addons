#version 440
// The wallpaper, with the bright pixels lifting with the music and a kick.
// The multiply is weighted by luminance, so lights and glints bloom while
// the dark parts of the picture stay put.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float level;         // 0 … 1, overall loudness eased
    float flash;         // 0 … 1, a kick falling away
    float glowBase;      // glow in silence
    float glowLevel;     // glow added by the loudness
    float glowFlash;     // glow added by a kick
    float glowDark;      // share of the glow a black pixel gets
    float glowBright;    // the extra a white pixel gets
    float glowGain;      // per-wallpaper multiplier for the whole glow
};
layout(binding = 1) uniform sampler2D source;

float lum(vec3 c) {
    return dot(c, vec3(0.299, 0.587, 0.114));
}

void main() {
    vec3 col = texture(source, qt_TexCoord0).rgb;
    float l = lum(col);
    float glow = (glowBase + glowLevel * level + glowFlash * flash) * glowGain;
    col *= 1.0 + glow * (glowDark + glowBright * l);
    fragColor = vec4(col, 1.0) * qt_Opacity;
}
