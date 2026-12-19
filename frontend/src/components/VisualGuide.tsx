import { useEffect, useMemo, useRef, useState } from 'react'
import type { LanguageCode } from '../lang'
import type { PlotZone, VideoScene, VisualGuideData } from '../types'

interface Props {
  visual: VisualGuideData
  language: LanguageCode
  speaking: boolean
  busy: boolean
  onNarrate: (script: string) => void
  onStop: () => void
}

const LABELS: Record<
  LanguageCode,
  {
    narrate: string
    stop: string
    loadingVoice: string
    replay: string
    pause: string
    play: string
    saveVideo: string
    waterSource: string
    zoneLabel: string
    cropsCount: string
    sceneLabel: string
    safetyNote: string
  }
> = {
  en: {
    narrate: 'Narrate Visual',
    stop: 'Stop Audio',
    loadingVoice: 'Loading voice…',
    replay: 'Replay',
    pause: 'Pause',
    play: 'Play',
    saveVideo: 'Save Video',
    waterSource: 'Water / Borewell',
    zoneLabel: 'Crop Zone',
    cropsCount: 'Crops Planned',
    sceneLabel: 'Scene',
    safetyNote: 'Dynamic visual guide · Confirm product names & amounts with local KVK',
  },
  hi: {
    narrate: 'वीडियो सुनें',
    stop: 'आवाज़ रोकें',
    loadingVoice: 'आवाज़ लोड हो रही है…',
    replay: 'फिर चलाएँ',
    pause: 'रोकें',
    play: 'चलाएँ',
    saveVideo: 'वीडियो सहेजें',
    waterSource: 'पानी / बोरवेल',
    zoneLabel: 'फसल भाग',
    cropsCount: 'कुल फसलें',
    sceneLabel: 'दृश्य',
    safetyNote: 'गतिशील दृश्य गाइड · दवा व मात्रा की पुष्टि स्थानीय KVK से करें',
  },
  te: {
    narrate: 'వీడియో వినండి',
    stop: 'ఆపండి',
    loadingVoice: 'వాయిస్ లోడ్ అవుతోంది…',
    replay: 'మళ్లీ ప్లే',
    pause: 'పాజ్',
    play: 'ప్లే',
    saveVideo: 'వీడియో సేవ్',
    waterSource: 'నీటి వనరు / బోరు',
    zoneLabel: 'పంట భాగం',
    cropsCount: 'పంటలు',
    sceneLabel: 'దృశ్యం',
    safetyNote: 'డైనమిక్ వీడియో గైడ్ · మందులు, పరిమాణాలకు స్థానిక KVK ను సంప్రదించండి',
  },
  ta: {
    narrate: 'வீடியோ கேளுங்கள்',
    stop: 'நிறுத்து',
    loadingVoice: 'குரல் ஏற்றப்படுகிறது…',
    replay: 'மீண்டும்',
    pause: 'இடைநிறுத்து',
    play: 'இயக்கு',
    saveVideo: 'வீடியோ சேமி',
    waterSource: 'நீர் ஆதாரம் / கிணறு',
    zoneLabel: 'பயிர் பகுதி',
    cropsCount: 'பயிர்கள்',
    sceneLabel: 'காட்சி',
    safetyNote: 'காட்சி வழிகாட்டி · மருந்து மற்றும் அளவுகளுக்கு உள்ளூர் KVK-யை அணுகவும்',
  },
  kn: {
    narrate: 'ವೀಡಿಯೊ ಕೇಳಿ',
    stop: 'ನಿಲ್ಲಿಸಿ',
    loadingVoice: 'ಧ್ವನಿ ಲೋಡ್ ಆಗುತ್ತಿದೆ…',
    replay: 'ಮತ್ತೆ ಪ್ಲೇ',
    pause: 'ವಿರಾಮ',
    play: 'ಪ್ಲೇ',
    saveVideo: 'ವೀಡಿಯೊ ಉಳಿಸಿ',
    waterSource: 'ನೀರಿನ ಮೂಲ / ಬೋರ್‌ವೆಲ್',
    zoneLabel: 'ಬೆಳೆ ಭಾಗ',
    cropsCount: 'ಬೆಳೆಗಳು',
    sceneLabel: 'ದೃಶ್ಯ',
    safetyNote: 'ಡೈನಾಮಿಕ್ ವೀಡಿಯೊ ಮಾರ್ಗದರ್ಶಿ · ಔಷಧಿ ಮತ್ತು ಪ್ರಮಾಣಕ್ಕೆ ಸ್ಥಳೀಯ KVK ಸಂಪರ್ಕಿಸಿ',
  },
  ml: {
    narrate: 'വീഡിയോ കേൾക്കൂ',
    stop: 'നിർത്തുക',
    loadingVoice: 'ശബ്ദം ലോഡ് ചെയ്യുന്നു…',
    replay: 'വീണ്ടും',
    pause: 'താൽക്കാലികമായി നിർത്തുക',
    play: 'പ്ലേ',
    saveVideo: 'വീഡിയോ സേവ്',
    waterSource: 'ജലസ്രോതസ്സ് / കിണർ',
    zoneLabel: 'വിള ഭാഗം',
    cropsCount: 'വിളകൾ',
    sceneLabel: 'രംഗം',
    safetyNote: 'ഡൈനാമിക് വീഡിയോ ഗൈഡ് · മരുന്നിനും അളവിനും പ്രാദേശിക KVK-യെ സമീപിക്കുക',
  },
  pa: {
    narrate: 'ਵੀਡੀਓ ਸੁਣੋ',
    stop: 'ਰੋਕੋ',
    loadingVoice: 'ਆਵਾਜ਼ ਲੋਡ ਹੋ ਰਹੀ ਹੈ…',
    replay: 'ਦੁਬਾਰਾ',
    pause: 'ਰੋਕੋ',
    play: 'ਚਲਾਓ',
    saveVideo: 'ਵੀਡੀਓ ਸੰਭਾਲੋ',
    waterSource: 'ਪਾਣੀ ਦਾ ਸਰੋਤ / ਟਿਊਬਵੈੱਲ',
    zoneLabel: 'ਫ਼ਸਲ ਹਿੱਸਾ',
    cropsCount: 'ਫ਼ਸਲਾਂ',
    sceneLabel: 'ਦ੍ਰਿਸ਼',
    safetyNote: 'ਡਾਇਨਾਮਿਕ ਵੀਡੀਓ ਗਾਈਡ · ਦਵਾਈ ਅਤੇ ਮਾਤਰਾ ਦੀ ਪੁਸ਼ਟੀ ਸਥਾਨਕ KVK ਤੋਂ ਕਰੋ',
  },
}

const ZONE_PALETTE: Record<string, { fill: string; stroke: string; badge: string }> = {
  main: { fill: '#DDF0DF', stroke: '#2F6B3F', badge: 'bg-emerald-700 text-white' },
  veg: { fill: '#D9EEF8', stroke: '#1D6A8A', badge: 'bg-sky-700 text-white' },
  border: { fill: '#FEF0C7', stroke: '#B57409', badge: 'bg-amber-700 text-white' },
  soil: { fill: '#EFE3D3', stroke: '#7A4E24', badge: 'bg-amber-900 text-white' },
}

const SCENE_MS = 4600

function resolveCropIcon(z: PlotZone): string {
  if (z.crop_icon) return z.crop_icon
  const n = z.name.toLowerCase()
  if (/cotton|kapas|పత్తి|कपास|பருத்தி|ಹತ್ತಿ|പരുത്തി|ਕਪਾਹ/.test(n)) return 'cotton'
  if (/jute|pat|జనప|जूट|சணல்|ಸೆಣಬು|ചണം|ਜੂਟ/.test(n)) return 'jute'
  if (/sugarcane|cane|చెరకు|गन्ना|கரும்பு|ಕಬ್ಬು|കരിമ്പ്|ਗੰਨਾ/.test(n)) return 'sugarcane'
  if (/groundnut|peanut|వేరుశనగ|मूंगफली|நிலக்கடலை|ಶೇಂಗಾ|നിലക്കടല|ਮੂੰਗਫਲੀ/.test(n)) return 'groundnut'
  if (/tomato|టమాట|टमाटर|தக்காளி|ಟೊಮೇಟೊ|തക്കാളി|ਟਮਾਟਰ/.test(n)) return 'tomato'
  if (/chilli|chili|mirchi|మిరప|मिर्च|மிளகாய்|ಮೆಣಸಿನಕಾಯಿ|മുളക്|ਮਿਰਚ/.test(n)) return 'chilli'
  if (/okra|bhindi|lady|బెండ|भिंडी|வெண்டை|ಬೆಂಡೆ|വെണ്ട|ਭਿੰਡੀ/.test(n)) return 'okra'
  if (/spinach|palak|leafy|greens|coriander|ఆకుకూర|पालक|साग|கீரை|ಸೊಪ್ಪು|ചീര|ਪਾਲਕ/.test(n)) return 'leafy_veg'
  if (/onion|potato|radish|carrot|ఉల్లి|प्याज|आलू|வெங்காயம்|ಈರುಳ್ಳಿ|ഉള്ളി|ਪਿਆਜ਼/.test(n)) return 'onion_root'
  if (/ragi|millet|jowar|bajra|రాగి|జొన్న|रागी|बाजरा|கேழ்வரகு|ರಾಗಿ|റாகி|ਰਾਗੀ/.test(n)) return 'ragi'
  if (/maize|corn|మొక్కజొన్న|मक्का|மக்காச்சோளம்|ಮೆಕ್ಕೆಜೋಳ|ചോളം|ਮੱਕੀ/.test(n)) return 'maize'
  if (/pulse|dal|gram|moong|tur|arhar|పప్పు|कంది|పెసర|दाल|मूंग|பயறு|ಬೇಳೆ|പയർ|ਦਾਲ/.test(n)) return 'pulses'
  if (/sunflower|mustard|oilseed|పొద్దుతిరుగుడు|सूरजमुखी|சூரியகாந்தி|ಸೂರ್ಯಕಾಂತಿ|സൂര്യകാന്തി|ਸੂਰਜਮੁਖੀ/.test(n)) return 'sunflower'
  if (/banana|papaya|guava|mango|fruit|orchard|అరటి|केला|फल|வாழை|ಬಾಳೆ|വാഴ|ਕੇਲਾ/.test(n)) return 'banana'
  if (/turmeric|ginger|spice|పసుపు|అల్లం|हल्दी|अदरक|மஞ்சள்|ಅರಿಶಿನ|മഞ്ഞൾ|ਹਲਦੀ/.test(n)) return 'turmeric'
  if (/marigold|flower|border|trap|బంతి|गेंदा|செண்டுமல்லி|ಚೆಂಡು|ചെണ്ടുമല്ലി|ਗੇਂਦਾ/.test(n)) return 'marigold'
  if (/compost|manure|vermi|soil|కంపోస్ట్|खाद|உரம்|ಗೊಬ್ಬರ|കമ്പോസ്റ്റ്|ਖਾਦ/.test(n)) return 'compost'
  return z.kind === 'veg' ? 'tomato' : z.kind === 'border' ? 'marigold' : z.kind === 'soil' ? 'compost' : 'paddy'
}

/** Crisp botanical illustration for each crop type (vegetables, cotton, jute, grains, fruits, spices) */
function CropFigureSvg({ icon, size = 'sm' }: { icon: string; size?: 'sm' | 'lg' }) {
  const cls = size === 'lg' ? 'w-14 h-14 shrink-0 rounded-2xl bg-paper border border-leaf-200 p-1.5' : 'w-9 h-9 shrink-0 rounded-xl bg-white/80 border border-black/10 p-1'
  return (
    <svg viewBox="0 0 48 48" className={cls} role="img" aria-hidden="true">
      {icon === 'cotton' && (
        <>
          <line x1="24" y1="42" x2="24" y2="18" stroke="#3F6212" strokeWidth="3" strokeLinecap="round" />
          <path d="M24 34 L13 26 M24 30 L35 22" stroke="#3F6212" strokeWidth="2.5" strokeLinecap="round" />
          {/* Fluffy white cotton bolls */}
          {[[13, 24], [35, 20], [24, 14]].map(([cx, cy], i) => (
            <g key={i}>
              <path d={`M${cx - 6} ${cy + 3} L${cx} ${cy + 7} L${cx + 6} ${cy + 3}`} fill="#65A30D" />
              <circle cx={cx - 3} cy={cy} r="4.5" fill="#FFFFFF" stroke="#CBD5E1" strokeWidth="1" />
              <circle cx={cx + 3} cy={cy} r="4.5" fill="#FFFFFF" stroke="#CBD5E1" strokeWidth="1" />
              <circle cx={cx} cy={cy - 3} r="4.5" fill="#F8FAFC" stroke="#CBD5E1" strokeWidth="1" />
            </g>
          ))}
        </>
      )}

      {icon === 'jute' && (
        <>
          {/* Tall golden-green jute bast fibre stalks */}
          {[14, 21, 28, 35].map((x, i) => (
            <g key={i}>
              <line x1={x} y1="43" x2={x + (i % 2 === 0 ? -1 : 1)} y2="8" stroke="#CA8A04" strokeWidth="2.6" strokeLinecap="round" />
              <ellipse cx={x - 3} cy={14 + i * 3} rx="4" ry="2" transform={`rotate(-30 ${x - 3} ${14 + i * 3})`} fill="#65A30D" />
              <ellipse cx={x + 3} cy={20 + i * 2} rx="4" ry="2" transform={`rotate(30 ${x + 3} ${20 + i * 2})`} fill="#84CC16" />
            </g>
          ))}
          <rect x="11" y="28" width="26" height="3" rx="1.5" fill="#92400E" />
        </>
      )}

      {icon === 'sugarcane' && (
        <>
          {[17, 29].map((x, i) => (
            <g key={i}>
              <line x1={x} y1="43" x2={x} y2="10" stroke="#65A30D" strokeWidth="4.5" strokeLinecap="round" />
              {[18, 26, 34].map(y => (
                <line key={y} x1={x - 3} y1={y} x2={x + 3} y2={y} stroke="#FEF08A" strokeWidth="1.5" />
              ))}
              <path d={`M${x} 12 Q${x - 10} 6 ${x - 12} 14`} stroke="#15803D" strokeWidth="2" fill="none" />
              <path d={`M${x} 12 Q${x + 10} 6 ${x + 12} 14`} stroke="#15803D" strokeWidth="2" fill="none" />
            </g>
          ))}
        </>
      )}

      {icon === 'groundnut' && (
        <>
          <line x1="10" y1="30" x2="38" y2="30" stroke="#92400E" strokeWidth="2" />
          <path d="M24 30 L24 14 M24 22 L15 16 M24 20 L33 15" stroke="#15803D" strokeWidth="2.5" strokeLinecap="round" />
          <ellipse cx="18" cy="36" rx="5" ry="3" fill="#D97706" />
          <ellipse cx="29" cy="37" rx="5" ry="3" fill="#B45309" />
        </>
      )}

      {icon === 'tomato' && (
        <>
          <line x1="24" y1="42" x2="24" y2="12" stroke="#15803D" strokeWidth="3" strokeLinecap="round" />
          <path d="M24 26 L14 20 M24 22 L34 16" stroke="#15803D" strokeWidth="2.2" />
          <circle cx="15" cy="27" r="5.5" fill="#EF4444" />
          <circle cx="33" cy="23" r="5.5" fill="#DC2626" />
          <circle cx="24" cy="34" r="5" fill="#F97316" />
          <path d="M13 22 L15 24 L17 22 M31 18 L33 20 L35 18" stroke="#166534" strokeWidth="1.5" fill="none" />
        </>
      )}

      {icon === 'chilli' && (
        <>
          <line x1="24" y1="42" x2="24" y2="12" stroke="#15803D" strokeWidth="3" strokeLinecap="round" />
          <path d="M18 18 Q12 28 15 36" stroke="#DC2626" strokeWidth="4" strokeLinecap="round" fill="none" />
          <path d="M30 16 Q36 26 32 34" stroke="#16A34A" strokeWidth="4" strokeLinecap="round" fill="none" />
        </>
      )}

      {icon === 'okra' && (
        <>
          <line x1="24" y1="42" x2="24" y2="12" stroke="#15803D" strokeWidth="3" strokeLinecap="round" />
          <path d="M17 28 L13 15" stroke="#4D7C0F" strokeWidth="4" strokeLinecap="round" />
          <path d="M31 25 L35 12" stroke="#65A30D" strokeWidth="4" strokeLinecap="round" />
          <ellipse cx="14" cy="31" rx="6" ry="3" fill="#22C55E" />
          <ellipse cx="34" cy="29" rx="6" ry="3" fill="#22C55E" />
        </>
      )}

      {icon === 'leafy_veg' && (
        <>
          <ellipse cx="17" cy="26" rx="7" ry="12" transform="rotate(-18 17 26)" fill="#22C55E" />
          <ellipse cx="31" cy="26" rx="7" ry="12" transform="rotate(18 31 26)" fill="#16A34A" />
          <ellipse cx="24" cy="22" rx="7" ry="13" fill="#4ADE80" />
          <line x1="24" y1="42" x2="24" y2="20" stroke="#14532D" strokeWidth="2" />
        </>
      )}

      {icon === 'onion_root' && (
        <>
          <path d="M24 22 L17 9 M24 22 L24 7 M24 22 L31 9" stroke="#22C55E" strokeWidth="2.5" strokeLinecap="round" />
          <ellipse cx="24" cy="32" rx="10" ry="9" fill="#C084FC" stroke="#7E22CE" strokeWidth="1.5" />
        </>
      )}

      {icon === 'ragi' && (
        <>
          <line x1="24" y1="43" x2="24" y2="18" stroke="#3F6212" strokeWidth="3" strokeLinecap="round" />
          {[-0.55, -0.18, 0.18, 0.55].map((ang, i) => (
            <ellipse
              key={i}
              cx={24 + Math.sin(ang) * 9}
              cy={13 - Math.cos(ang) * 3}
              rx="2.6"
              ry="7"
              transform={`rotate(${(ang * 180) / Math.PI} ${24 + Math.sin(ang) * 9} ${13 - Math.cos(ang) * 3})`}
              fill="#B45309"
            />
          ))}
        </>
      )}

      {icon === 'maize' && (
        <>
          <line x1="24" y1="43" x2="24" y2="10" stroke="#15803D" strokeWidth="3.5" strokeLinecap="round" />
          <ellipse cx="30" cy="24" rx="4.5" ry="9" transform="rotate(20 30 24)" fill="#FACC15" stroke="#CA8A04" strokeWidth="1.5" />
          <path d="M24 28 Q12 24 10 32" stroke="#22C55E" strokeWidth="3" fill="none" />
        </>
      )}

      {icon === 'pulses' && (
        <>
          <line x1="24" y1="42" x2="24" y2="12" stroke="#15803D" strokeWidth="3" strokeLinecap="round" />
          <path d="M24 22 Q13 24 12 33" stroke="#65A30D" strokeWidth="4.5" strokeLinecap="round" fill="none" />
          <path d="M24 18 Q35 20 36 29" stroke="#84CC16" strokeWidth="4.5" strokeLinecap="round" fill="none" />
        </>
      )}

      {icon === 'sunflower' && (
        <>
          <line x1="24" y1="43" x2="24" y2="22" stroke="#15803D" strokeWidth="3" />
          <circle cx="24" cy="17" r="10" fill="#FACC15" />
          <circle cx="24" cy="17" r="5.5" fill="#78350F" />
        </>
      )}

      {icon === 'banana' && (
        <>
          <line x1="20" y1="43" x2="20" y2="14" stroke="#4D7C0F" strokeWidth="4" strokeLinecap="round" />
          <ellipse cx="12" cy="14" rx="9" ry="4" transform="rotate(-25 12 14)" fill="#22C55E" />
          <ellipse cx="30" cy="14" rx="10" ry="4" transform="rotate(20 30 14)" fill="#16A34A" />
          <path d="M24 22 Q32 24 31 32 M24 25 Q30 27 29 34" stroke="#FACC15" strokeWidth="3" strokeLinecap="round" fill="none" />
        </>
      )}

      {icon === 'turmeric' && (
        <>
          <path d="M24 24 L16 10 M24 24 L24 8 M24 24 L32 10" stroke="#16A34A" strokeWidth="3" strokeLinecap="round" />
          <ellipse cx="24" cy="33" rx="10" ry="5" fill="#D97706" />
          <ellipse cx="17" cy="36" rx="5" ry="3.5" fill="#F59E0B" />
          <ellipse cx="31" cy="36" rx="5" ry="3.5" fill="#F59E0B" />
        </>
      )}

      {icon === 'marigold' && (
        <>
          <line x1="24" y1="43" x2="24" y2="22" stroke="#15803D" strokeWidth="3" />
          <circle cx="24" cy="17" r="9" fill="#F97316" />
          <circle cx="24" cy="17" r="5" fill="#FACC15" />
        </>
      )}

      {icon === 'compost' && (
        <>
          <path d="M8 38 Q24 14 40 38 Z" fill="#6D4C3D" />
          <circle cx="20" cy="28" r="2.5" fill="#84CC16" />
          <circle cx="28" cy="30" r="2.5" fill="#FACC15" />
        </>
      )}

      {(icon === 'paddy' || !['cotton', 'jute', 'sugarcane', 'groundnut', 'tomato', 'chilli', 'okra', 'leafy_veg', 'onion_root', 'ragi', 'maize', 'pulses', 'sunflower', 'banana', 'turmeric', 'marigold', 'compost'].includes(icon)) && (
        <>
          <line x1="24" y1="43" x2="24" y2="16" stroke="#15803D" strokeWidth="3" strokeLinecap="round" />
          <path d="M24 16 Q34 18 35 28" stroke="#EAB308" strokeWidth="4" strokeLinecap="round" fill="none" />
          <path d="M24 28 Q13 22 11 30" stroke="#22C55E" strokeWidth="2.5" fill="none" />
        </>
      )}
    </svg>
  )
}

function drawRoundedRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.lineTo(x + w - r, y)
  ctx.quadraticCurveTo(x + w, y, x + w, y + r)
  ctx.lineTo(x + w, y + h - r)
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h)
  ctx.lineTo(x + r, y + h)
  ctx.quadraticCurveTo(x, y + h, x, y + h - r)
  ctx.lineTo(x, y + r)
  ctx.quadraticCurveTo(x, y, x + r, y)
  ctx.closePath()
}

function renderVideoFrame(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  tSec: number,
  sceneProgress: number,
  sceneIdx: number,
  totalScenes: number,
  cropName: string,
  plantForm: 'grain' | 'bush' | 'tall' | 'root' | 'broadleaf',
  sc: VideoScene,
) {
  ctx.clearRect(0, 0, w, h)

  const sky = ctx.createLinearGradient(0, 0, 0, h * 0.72)
  if (sc.soil_state === 'dry') {
    sky.addColorStop(0, '#FEF3C7')
    sky.addColorStop(1, '#FDE68A')
  } else if (sc.soil_state === 'waterlogged') {
    sky.addColorStop(0, '#CBD5E1')
    sky.addColorStop(1, '#E0F2FE')
  } else {
    sky.addColorStop(0, '#E0F2FE')
    sky.addColorStop(1, '#ECFDF5')
  }
  ctx.fillStyle = sky
  ctx.fillRect(0, 0, w, h)

  if (sc.soil_state !== 'waterlogged') {
    const sunPulse = 24 + Math.sin(tSec * 2.4) * 3
    ctx.fillStyle = 'rgba(251, 191, 36, 0.22)'
    ctx.beginPath()
    ctx.arc(w - 64, 48, sunPulse + 10, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = '#FBBF24'
    ctx.beginPath()
    ctx.arc(w - 64, 48, sunPulse * 0.65, 0, Math.PI * 2)
    ctx.fill()
  }

  ctx.fillStyle = '#BBF7D0'
  ctx.beginPath()
  ctx.moveTo(0, h * 0.68)
  ctx.quadraticCurveTo(w * 0.3, h * 0.56, w * 0.65, h * 0.65)
  ctx.quadraticCurveTo(w * 0.85, h * 0.7, w, h * 0.62)
  ctx.lineTo(w, h)
  ctx.lineTo(0, h)
  ctx.fill()

  const groundY = h * 0.7
  ctx.fillStyle =
    sc.soil_state === 'dry'
      ? '#D97706'
      : sc.soil_state === 'waterlogged'
      ? '#57534E'
      : '#6D4C3D'
  ctx.fillRect(0, groundY, w, h - groundY)

  if (sc.soil_state === 'raised_bed') {
    ctx.fillStyle = '#5C4033'
    for (const bx of [130, 310, 490]) {
      ctx.beginPath()
      ctx.moveTo(bx - 70, groundY)
      ctx.lineTo(bx - 52, groundY - 18)
      ctx.lineTo(bx + 52, groundY - 18)
      ctx.lineTo(bx + 70, groundY)
      ctx.fill()
    }
    ctx.fillStyle = '#38BDF8'
    const flow = (tSec * 45) % 24
    for (const fx of [220, 400]) {
      ctx.fillRect(fx - 16, groundY - 6, 32, 8)
      ctx.fillStyle = '#0284C7'
      ctx.fillRect(fx - 10 + flow * 0.3, groundY - 4, 8, 3)
      ctx.fillStyle = '#38BDF8'
    }
  } else if (sc.soil_state === 'waterlogged') {
    ctx.fillStyle = 'rgba(56, 189, 248, 0.55)'
    ctx.fillRect(0, groundY - 8, w, 12)
  } else if (sc.soil_state === 'dry') {
    ctx.strokeStyle = '#92400E'
    ctx.lineWidth = 2
    for (let cx = 40; cx < w; cx += 68) {
      ctx.beginPath()
      ctx.moveTo(cx, groundY + 6)
      ctx.lineTo(cx + 10, groundY + 22)
      ctx.lineTo(cx - 4, groundY + 38)
      ctx.stroke()
    }
  }

  const baseY = sc.soil_state === 'raised_bed' ? groundY - 18 : groundY
  const leafFill =
    sc.plant_health === 'yellowing'
      ? '#EAB308'
      : sc.plant_health === 'wilting'
      ? '#A16207'
      : '#2E7D32'
  const leafAccent =
    sc.plant_health === 'yellowing'
      ? '#FDE047'
      : sc.plant_health === 'wilting'
      ? '#CA8A04'
      : '#4CAF50'

  const plantPositions = [135, 255, 375, 495]
  plantPositions.forEach((px, idx) => {
    const sway = Math.sin(tSec * 2.2 + idx * 0.9) * 5
    const wiltDrop = sc.plant_health === 'wilting' ? 14 : 0

    if (plantForm === 'root' || sc.action === 'compost' || sc.action === 'irrigate') {
      ctx.strokeStyle = '#FDE68A'
      ctx.lineWidth = 2
      ctx.beginPath()
      ctx.moveTo(px, baseY)
      ctx.lineTo(px - 14, baseY + 28)
      ctx.moveTo(px, baseY)
      ctx.lineTo(px + 14, baseY + 28)
      ctx.stroke()
      if (plantForm === 'root') {
        ctx.fillStyle = '#EA580C'
        ctx.beginPath()
        ctx.ellipse(px, baseY + 20, 12, 8, 0, 0, Math.PI * 2)
        ctx.fill()
      }
    }

    ctx.strokeStyle = leafFill
    ctx.lineWidth = plantForm === 'tall' ? 6 : 4
    ctx.lineCap = 'round'
    ctx.beginPath()
    ctx.moveTo(px, baseY)
    const topY = plantForm === 'tall' ? baseY - 108 : plantForm === 'grain' ? baseY - 92 : baseY - 78
    ctx.quadraticCurveTo(px + sway * 0.5, (baseY + topY) / 2, px + sway, topY + wiltDrop)
    ctx.stroke()

    ctx.fillStyle = leafAccent
    if (plantForm === 'grain') {
      for (const side of [-1, 1]) {
        ctx.beginPath()
        ctx.moveTo(px + sway * 0.4, baseY - 38)
        ctx.quadraticCurveTo(px + side * 34 + sway, baseY - 58 + wiltDrop, px + side * 44 + sway, baseY - 26 + wiltDrop)
        ctx.quadraticCurveTo(px + side * 22 + sway, baseY - 42, px + sway * 0.4, baseY - 34)
        ctx.fill()
      }
      ctx.fillStyle = sc.action === 'harvest' ? '#F59E0B' : '#84CC16'
      for (const ang of [-0.45, -0.15, 0.15, 0.45]) {
        ctx.save()
        ctx.translate(px + sway, topY + wiltDrop)
        ctx.rotate(ang)
        ctx.beginPath()
        ctx.ellipse(0, -10, 4, 12, 0, 0, Math.PI * 2)
        ctx.fill()
        ctx.restore()
      }
    } else if (plantForm === 'bush') {
      for (const [dy, side] of [
        [-28, -1],
        [-44, 1],
        [-60, -1],
      ]) {
        ctx.beginPath()
        ctx.ellipse(px + side * 18 + sway * 0.7, baseY + dy + wiltDrop, 16, 7, side * 0.4, 0, Math.PI * 2)
        ctx.fill()
      }
      ctx.fillStyle = sc.action === 'harvest' ? '#EF4444' : '#FACC15'
      ctx.beginPath()
      ctx.arc(px + 10 + sway * 0.7, baseY - 40 + wiltDrop, 5, 0, Math.PI * 2)
      ctx.fill()
    } else if (plantForm === 'tall') {
      for (const side of [-1, 1]) {
        ctx.beginPath()
        ctx.ellipse(px + side * 28 + sway, topY + 18 + wiltDrop, 30, 9, side * 0.35, 0, Math.PI * 2)
        ctx.fill()
      }
    } else {
      for (const side of [-1, 1]) {
        ctx.beginPath()
        ctx.ellipse(px + side * 20 + sway * 0.8, baseY - 46 + wiltDrop, 20, 9, side * 0.45, 0, Math.PI * 2)
        ctx.fill()
      }
    }

    if (sc.plant_health === 'spotted') {
      ctx.fillStyle = '#92400E'
      ctx.beginPath()
      ctx.arc(px + 14 + sway * 0.7, baseY - 44, 3.5, 0, Math.PI * 2)
      ctx.arc(px - 12 + sway * 0.7, baseY - 38, 3, 0, Math.PI * 2)
      ctx.fill()
    } else if (sc.plant_health === 'pests') {
      const bugX = px + Math.cos(tSec * 4 + idx) * 14
      const bugY = baseY - 54 + Math.sin(tSec * 5 + idx) * 6
      ctx.fillStyle = '#DC2626'
      ctx.beginPath()
      ctx.arc(bugX, bugY, 4, 0, Math.PI * 2)
      ctx.fill()
    }
  })

  if (sc.action === 'inspect') {
    const scanX = 160 + ((Math.sin(tSec * 1.4) + 1) / 2) * 320
    const scanY = baseY - 52
    ctx.strokeStyle = '#F59E0B'
    ctx.lineWidth = 4
    ctx.beginPath()
    ctx.arc(scanX, scanY, 32, 0, Math.PI * 2)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(scanX + 22, scanY + 22)
    ctx.lineTo(scanX + 46, scanY + 46)
    ctx.stroke()
  } else if (sc.action === 'spray') {
    ctx.strokeStyle = '#0284C7'
    ctx.lineWidth = 3
    ctx.beginPath()
    ctx.moveTo(26, 76)
    ctx.lineTo(104, 76)
    ctx.lineTo(94, 68)
    ctx.moveTo(104, 76)
    ctx.lineTo(94, 84)
    ctx.stroke()

    ctx.fillStyle = 'rgba(56, 189, 248, 0.32)'
    ctx.beginPath()
    ctx.moveTo(72, baseY - 56)
    ctx.lineTo(240, baseY - 82)
    ctx.lineTo(240, baseY - 22)
    ctx.closePath()
    ctx.fill()

    ctx.fillStyle = '#0284C7'
    for (let i = 0; i < 10; i++) {
      const dx = 92 + ((tSec * 110 + i * 23) % 145)
      const dy = baseY - 62 + ((i * 17) % 34)
      ctx.beginPath()
      ctx.arc(dx, dy, 3, 0, Math.PI * 2)
      ctx.fill()
    }
  } else if (sc.action === 'irrigate') {
    ctx.strokeStyle = '#1E293B'
    ctx.lineWidth = 5
    ctx.beginPath()
    ctx.moveTo(60, baseY - 4)
    ctx.lineTo(w - 60, baseY - 4)
    ctx.stroke()
    const dropY = baseY + ((tSec * 36) % 18)
    ctx.fillStyle = '#0284C7'
    for (const px of plantPositions) {
      ctx.beginPath()
      ctx.arc(px, dropY, 4, 0, Math.PI * 2)
      ctx.fill()
    }
  } else if (sc.action === 'drain') {
    ctx.strokeStyle = '#0284C7'
    ctx.lineWidth = 4
    const shift = (tSec * 50) % 40
    for (let x = 80; x < w - 80; x += 90) {
      ctx.beginPath()
      ctx.moveTo(x + shift * 0.4, groundY + 12)
      ctx.lineTo(x + 36 + shift * 0.4, groundY + 12)
      ctx.lineTo(x + 28 + shift * 0.4, groundY + 6)
      ctx.stroke()
    }
  } else if (sc.action === 'soil_test') {
    drawRoundedRect(ctx, 26, 62, 134, 66, 12)
    ctx.fillStyle = 'rgba(255,255,255,0.92)'
    ctx.fill()
    ctx.strokeStyle = '#2F6B3F'
    ctx.lineWidth = 2
    ctx.stroke()
    ctx.fillStyle = '#163820'
    ctx.font = 'bold 13px sans-serif'
    ctx.fillText('SOIL / pH CHECK', 40, 86)
    ctx.fillStyle = '#22C55E'
    ctx.fillRect(40, 96, 104, 12)
    const needleX = 68 + Math.sin(tSec * 2) * 18
    ctx.fillStyle = '#1E293B'
    ctx.fillRect(needleX, 92, 4, 20)
  } else if (sc.action === 'compost') {
    ctx.fillStyle = '#4A3222'
    ctx.beginPath()
    ctx.arc(68, baseY, 34, Math.PI, 0)
    ctx.fill()
    ctx.fillStyle = '#84CC16'
    for (let i = 0; i < 6; i++) {
      const nx = 96 + ((tSec * 45 + i * 28) % 140)
      ctx.beginPath()
      ctx.arc(nx, baseY + 12, 3.5, 0, Math.PI * 2)
      ctx.fill()
    }
  } else if (sc.action === 'prune') {
    const targetX = plantPositions[1]
    ctx.strokeStyle = '#DC2626'
    ctx.lineWidth = 3
    ctx.beginPath()
    ctx.arc(targetX, baseY - 44, 22 + Math.sin(tSec * 4) * 3, 0, Math.PI * 2)
    ctx.stroke()
  }

  ctx.font = 'bold 13px sans-serif'
  const leftTag = cropName ? `${cropName} · ${sc.badge}` : sc.badge
  const tagW = Math.min(w - 130, ctx.measureText(leftTag).width + 26)
  drawRoundedRect(ctx, 14, 14, tagW, 28, 14)
  ctx.fillStyle = 'rgba(22, 56, 32, 0.88)'
  ctx.fill()
  ctx.fillStyle = '#FFFFFF'
  ctx.fillText(leftTag, 27, 32)

  drawRoundedRect(ctx, w - 82, 14, 68, 28, 14)
  ctx.fillStyle = 'rgba(30, 41, 59, 0.84)'
  ctx.fill()
  ctx.fillStyle = '#FFFFFF'
  ctx.textAlign = 'center'
  ctx.fillText(`${sceneIdx + 1} / ${totalScenes}`, w - 48, 32)
  ctx.textAlign = 'left'

  drawRoundedRect(ctx, 14, h - 52, w - 28, 38, 10)
  ctx.fillStyle = 'rgba(15, 23, 42, 0.78)'
  ctx.fill()
  ctx.fillStyle = '#F8FAFC'
  ctx.font = '600 13px sans-serif'
  const cap = sc.caption.length > 76 ? sc.caption.slice(0, 74) + '…' : sc.caption
  ctx.fillText(cap, 26, h - 29)

  ctx.fillStyle = 'rgba(255,255,255,0.28)'
  ctx.fillRect(14, h - 9, w - 28, 4)
  const overallProgress = (sceneIdx + sceneProgress) / Math.max(1, totalScenes)
  ctx.fillStyle = '#4ADE80'
  ctx.fillRect(14, h - 9, (w - 28) * Math.min(1, overallProgress), 4)
}

export default function VisualGuide({ visual, language, speaking, busy, onNarrate, onStop }: Props) {
  const t = LABELS[language] ?? LABELS.en
  const count = visual.mode === 'plot_plan' ? visual.zones.length : visual.scenes.length
  const [activeIdx, setActiveIdx] = useState(0)
  const [playing, setPlaying] = useState(true)
  const [sceneProgress, setSceneProgress] = useState(0)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    setActiveIdx(0)
    setSceneProgress(0)
    setPlaying(true)
  }, [visual])

  useEffect(() => {
    if (visual.mode !== 'video_guide') return
    let raf = 0
    let lastTs = performance.now()
    let elapsedInScene = sceneProgress * SCENE_MS

    const tick = (now: number) => {
      const dt = Math.min(100, now - lastTs)
      lastTs = now
      if (playing) {
        elapsedInScene += dt
        if (elapsedInScene >= SCENE_MS) {
          elapsedInScene = 0
          setActiveIdx(prev => (prev + 1) % Math.max(1, count))
        }
        setSceneProgress(elapsedInScene / SCENE_MS)
      }

      const canvas = canvasRef.current
      const ctx = canvas?.getContext('2d')
      const sc = visual.scenes[activeIdx] ?? visual.scenes[0]
      if (canvas && ctx && sc) {
        renderVideoFrame(
          ctx,
          canvas.width,
          canvas.height,
          now / 1000,
          elapsedInScene / SCENE_MS,
          activeIdx,
          visual.scenes.length,
          visual.crop_name,
          visual.plant_form,
          sc,
        )
      }
      raf = requestAnimationFrame(tick)
    }

    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visual, activeIdx, playing, count])

  useEffect(() => {
    if (visual.mode !== 'plot_plan' || !playing || count <= 1) return
    const timer = window.setInterval(() => {
      setActiveIdx(prev => (prev + 1) % count)
    }, 4500)
    return () => window.clearInterval(timer)
  }, [visual.mode, playing, count])

  const narrationScript = useMemo(() => {
    if (visual.mode === 'plot_plan') {
      const lines = visual.zones.map(z => `${z.name}: ${z.area}. ${z.tip}`)
      return `${visual.title}. ${visual.dimensions ? visual.dimensions + '. ' : ''}${lines.join(' ')}`
    }
    const lines = visual.scenes.map(s => `${s.heading}. ${s.caption}`)
    return `${visual.title}. ${lines.join(' ')}`
  }, [visual])

  const toggleAudio = () => {
    if (speaking || busy) {
      onStop()
    } else {
      setActiveIdx(0)
      setSceneProgress(0)
      setPlaying(true)
      onNarrate(narrationScript)
    }
  }

  const downloadWebm = () => {
    const canvas = canvasRef.current
    if (!canvas || typeof MediaRecorder === 'undefined') return
    try {
      const stream = canvas.captureStream(30)
      const rec = new MediaRecorder(stream, { mimeType: 'video/webm' })
      const chunks: BlobPart[] = []
      rec.ondataavailable = e => {
        if (e.data.size > 0) chunks.push(e.data)
      }
      rec.onstop = () => {
        const blob = new Blob(chunks, { type: 'video/webm' })
        const url = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = 'annadaatha-field-guide.webm'
        a.click()
        URL.revokeObjectURL(url)
      }
      setActiveIdx(0)
      setSceneProgress(0)
      setPlaying(true)
      rec.start()
      window.setTimeout(() => {
        if (rec.state !== 'inactive') rec.stop()
      }, Math.min(14000, count * SCENE_MS))
    } catch {
      /* ignore unsupported browser codec */
    }
  }

  return (
    <div className="mt-3 rounded-2xl bg-paper border border-leaf-200 p-4 shadow-inner">
      <div className="flex items-start justify-between gap-2 flex-wrap mb-3">
        <div>
          <h4 className="font-display font-bold text-leaf-900 text-base">{visual.title}</h4>
          {visual.mode === 'plot_plan' && (
            <div className="mt-1 flex items-center gap-2 flex-wrap">
              {visual.dimensions && (
                <span className="inline-block rounded-full bg-soil-100 text-soil-700 text-xs font-semibold px-3 py-0.5">
                  {visual.dimensions}
                </span>
              )}
              <span className="inline-block rounded-full bg-leaf-100 text-leaf-700 text-xs font-semibold px-3 py-0.5">
                {visual.zones.length} {t.cropsCount}
              </span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            onClick={toggleAudio}
            className="min-h-10 px-3.5 rounded-full bg-leaf-600 text-white text-sm font-semibold inline-flex items-center gap-1.5 hover:bg-leaf-700"
          >
            {busy ? (
              <span className="w-3.5 h-3.5 rounded-full border-2 border-white/40 border-t-white animate-spin" />
            ) : (
              <span>{speaking ? '⏹' : '🔊'}</span>
            )}
            {speaking ? t.stop : busy ? t.loadingVoice : t.narrate}
          </button>

          <button
            type="button"
            onClick={() => setPlaying(p => !p)}
            className="min-h-10 px-3 rounded-full border border-leaf-200 bg-white text-xs font-semibold text-leaf-700 hover:bg-leaf-50"
          >
            {playing ? `⏸ ${t.pause}` : `▶ ${t.play}`}
          </button>

          {visual.mode === 'video_guide' && (
            <button
              type="button"
              onClick={downloadWebm}
              className="min-h-10 px-3 rounded-full border border-leaf-200 bg-white text-xs font-semibold text-leaf-700 hover:bg-leaf-50"
            >
              ⬇ {t.saveVideo}
            </button>
          )}
        </div>
      </div>

      {visual.mode === 'plot_plan' ? (
        <div>
          <div className="rounded-2xl bg-white border border-leaf-200 p-3">
            <div className="flex items-center justify-between text-xs text-sky-700 font-semibold mb-2">
              <span>💧 {t.waterSource}</span>
              <span>
                {t.zoneLabel} {activeIdx + 1} / {visual.zones.length}
              </span>
            </div>

            {/* Flexible N-Crop Proportional Plot Blueprint (supports 2 to 10+ crops) */}
            <div className="grid grid-cols-12 gap-2">
              {visual.zones.map((z, idx) => {
                const pal = ZONE_PALETTE[z.kind] ?? ZONE_PALETTE.main
                const isSelected = idx === activeIdx
                const iconKey = resolveCropIcon(z)
                const span =
                  z.share >= 45
                    ? 'col-span-12 sm:col-span-6'
                    : z.share >= 28
                    ? 'col-span-6 sm:col-span-6'
                    : 'col-span-6 sm:col-span-4'
                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => {
                      setActiveIdx(idx)
                      setPlaying(false)
                    }}
                    style={{
                      backgroundColor: pal.fill,
                      borderColor: isSelected ? '#344A78' : pal.stroke,
                    }}
                    className={`${span} rounded-xl border-2 p-2.5 text-left transition-all flex flex-col justify-between ${
                      isSelected ? 'ring-2 ring-leaf-600 scale-[1.01] shadow-md' : 'opacity-90 hover:opacity-100'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span className={`text-[11px] font-bold px-2 py-0.5 rounded-full ${pal.badge}`}>
                        {z.share}%
                      </span>
                      <span className="text-[11px] font-semibold text-ink/70 truncate">{z.area}</span>
                    </div>
                    <div className="mt-2 flex items-center gap-2">
                      <CropFigureSvg icon={iconKey} size="sm" />
                      <p className="font-bold text-sm text-ink leading-snug">{z.name}</p>
                    </div>
                  </button>
                )
              })}
            </div>
          </div>

          {visual.zones[activeIdx] && (
            <div className="mt-2.5 rounded-xl bg-white border border-leaf-100 px-3.5 py-2.5 flex items-center gap-3">
              <CropFigureSvg icon={resolveCropIcon(visual.zones[activeIdx])} size="lg" />
              <div className="min-w-0 flex-1">
                <p className="text-xs font-bold uppercase tracking-wide text-leaf-700">
                  {visual.zones[activeIdx].name} · {visual.zones[activeIdx].area}
                </p>
                <p className="mt-0.5 text-sm text-ink">{visual.zones[activeIdx].tip}</p>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div>
          <canvas
            ref={canvasRef}
            width={640}
            height={270}
            className="w-full h-48 sm:h-56 rounded-2xl border border-leaf-200 shadow-sm bg-sky-50"
          />

          {visual.scenes[activeIdx] && (
            <div className="mt-2.5 rounded-xl bg-white border border-leaf-100 px-3.5 py-2.5">
              <p className="text-xs font-bold uppercase tracking-wide text-leaf-700">
                {t.sceneLabel} {activeIdx + 1} / {visual.scenes.length} · {visual.scenes[activeIdx].heading}
              </p>
              <p className="mt-0.5 text-sm text-ink">{visual.scenes[activeIdx].caption}</p>
            </div>
          )}

          <div className="mt-2.5 flex gap-1.5 flex-wrap">
            {visual.scenes.map((sc, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => {
                  setActiveIdx(idx)
                  setSceneProgress(0)
                }}
                className={`px-3 py-1 rounded-full text-xs font-semibold border transition-colors ${
                  idx === activeIdx
                    ? 'bg-leaf-600 text-white border-leaf-600'
                    : 'bg-white text-ink/80 border-leaf-200 hover:bg-leaf-50'
                }`}
              >
                {idx + 1}. {sc.heading}
              </button>
            ))}
          </div>
        </div>
      )}

      <p className="mt-2.5 text-[11px] text-ink/60">{t.safetyNote}</p>
    </div>
  )
}