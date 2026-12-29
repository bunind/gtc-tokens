// The brands. Each one is a palette: 11 tinted neutrals (lightest to darkest) and a primary for light and dark, all from one hue.
export const TENANTS = 'alder birch cedar dune ember fjord grove harbor iris jade kelp lotus maple nova onyx pearl quartz reef sage tide'.split(' ');
export const NEW_BRAND = 'zinnia'; // the brand the agent adds
const NL = [0.985, 0.967, 0.92, 0.87, 0.71, 0.55, 0.44, 0.37, 0.27, 0.21, 0.13];
const enc = v => v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055;
function oklch(L, C, h) { // -> '#rrggbb'; chroma is reduced until the colour fits sRGB
  for (let c = C; ; c *= 0.95) {
    const a = c * Math.cos(h * Math.PI / 180), b = c * Math.sin(h * Math.PI / 180);
    const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
    const rgb = [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
    if (c < 1e-4 || rgb.every(v => v >= -1e-4 && v <= 1 + 1e-4)) return '#' + rgb.map(v => Math.round(Math.min(1, Math.max(0, enc(Math.max(0, v)))) * 255).toString(16).padStart(2, '0')).join('');
  }
}
// Golden-angle hues, so neighboring brands differ. The new brand takes the slot after the last one.
const slot = name => name === NEW_BRAND ? TENANTS.length : TENANTS.indexOf(name);
const hue = name => (slot(name) * 137.5 + 5) % 360;
export const palette = name => { const h = hue(name), neutrals = NL.map(L => oklch(L, 0.03, h));
  return { neutrals, primary: oklch(0.52, 0.16, h), label: '#ffffff', primaryDark: oklch(0.8, 0.12, h), labelDark: neutrals[10] }; };
// CIE L*, 0 to 100
export const lightness = c => { const y = c.map(v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4).reduce((a, v, i) => a + v * [0.2126, 0.7152, 0.0722][i], 0);
  return y > 216 / 24389 ? 116 * Math.cbrt(y) - 16 : y * 24389 / 27; };
