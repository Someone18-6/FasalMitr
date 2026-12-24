import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api } from '../api'
import type { LanguageCode } from '../lang'
import type { RiskCase } from '../types'

interface CropItem {
  key: string
  category: string
  names: Record<LanguageCode, string>
}

const FALLBACK_CROPS: CropItem[] = [
  { key: 'rice', category: 'cereals', names: { en: 'Rice', hi: 'धान', te: 'వరి', ta: 'நெல்', kn: 'ಭತ್ತ', ml: 'നെല്ല്' } },
  { key: 'tomato', category: 'vegetables', names: { en: 'Tomato', hi: 'टमाटर', te: 'టమాటా', ta: 'தக்காளி', kn: 'ಟೊಮೇಟೊ', ml: 'തക്കാളി' } },
  { key: 'chilli', category: 'vegetables', names: { en: 'Chilli', hi: 'मिर्च', te: 'మిరప', ta: 'மிளகாய்', kn: 'ಮೆಣಸಿನಕಾಯಿ', ml: 'മുളക്' } },
  { key: 'cotton', category: 'cash', names: { en: 'Cotton', hi: 'कपास', te: 'పత్తి', ta: 'பருத்தி', kn: 'ಹತ್ತಿ', ml: 'പരുത്തി' } },
  { key: 'groundnut', category: 'oilseeds', names: { en: 'Groundnut', hi: 'मूंगफली', te: 'వేరుశనగ', ta: 'நிலக்கடலை', kn: 'ಶೇಂಗಾ', ml: 'നിലക്കടല' } },
  { key: 'wheat', category: 'cereals', names: { en: 'Wheat', hi: 'गेहूं', te: 'గోధుమ', ta: 'கோதுமை', kn: 'ಗೋಧಿ', ml: 'ഗോതമ്പ്' } },
  { key: 'mango', category: 'fruits', names: { en: 'Mango', hi: 'आम', te: 'మామిడి', ta: 'மாம்பழம்', kn: 'ಮಾವು', ml: 'മാങ്ങ' } },
]

const STAGES = ['seedling', 'vegetative', 'flowering', 'fruiting', 'grain_fill', 'maturity'] as const
const OBS_OPTIONS = [
  'spots', 'lesions', 'powder', 'insects', 'webbing', 'curling', 'spreading',
  'wilting', 'waterlogging', 'dry_soil', 'uniform_yellowing', 'tip_burn',
] as const

const UI: Record<LanguageCode, {
  title: string
  subtitle: string
  photoLabel: string
  takePhoto: string
  closeCamera: string
  phoneCamera: string
  capture: string
  cancel: string
  cameraError: string
  noCamera: string
  crop: string
  stage: string
  village: string
  plotId: string
  useLocation: string
  locLoading: string
  locDenied: string
  locUnsupported: string
  observations: string
  notesPlaceholder: string
  analyze: string
  analyzing: string
  needPhoto: string
  failed: string
  risk: string
  stress: string
  confidence: string
  uncertainty: string
  photoTip: string
  nextSteps: string
  ipmActions: string
  stages: Record<(typeof STAGES)[number], string>
  obs: Record<(typeof OBS_OPTIONS)[number], string>
}> = {
  en: {
    title: 'Early Crop Stress Screening',
    subtitle: 'Combines leaf image quality & screening, 7-day weather history, growth stage, and field observations.',
    photoLabel: 'Leaf / plant photo',
    takePhoto: 'Take Photo',
    closeCamera: 'Close Camera',
    phoneCamera: 'Use Phone Camera',
    capture: 'Capture',
    cancel: 'Cancel',
    cameraError: 'Camera access denied or unavailable. Please use Choose File instead.',
    noCamera: 'Live camera is not supported in this browser.',
    crop: 'Crop',
    stage: 'Growth stage',
    village: 'Village',
    plotId: 'Plot ID',
    useLocation: 'Use My Location (for Weather)',
    locLoading: 'Getting location…',
    locDenied: 'Location denied — using default coordinates.',
    locUnsupported: 'Geolocation not supported in this browser.',
    observations: 'Field observations',
    notesPlaceholder: 'Optional notes (e.g. spreading along field edge)',
    analyze: 'Analyze Risk',
    analyzing: 'Analyzing…',
    needPhoto: 'Please upload or capture a leaf photo first.',
    failed: 'Screening failed.',
    risk: 'Risk',
    stress: 'Stress',
    confidence: 'Confidence',
    uncertainty: 'Uncertainty flagged:',
    photoTip: 'Photo tip:',
    nextSteps: 'Next verification steps',
    ipmActions: 'Safe IPM actions',
    stages: { seedling: 'seedling', vegetative: 'vegetative', flowering: 'flowering', fruiting: 'fruiting', grain_fill: 'grain fill', maturity: 'maturity' },
    obs: { spots: 'spots', lesions: 'lesions', powder: 'powder', insects: 'insects', webbing: 'webbing', curling: 'curling', spreading: 'spreading', wilting: 'wilting', waterlogging: 'waterlogging', dry_soil: 'dry soil', uniform_yellowing: 'uniform yellowing', tip_burn: 'tip burn' },
  },
  hi: {
    title: 'प्रारंभिक फसल तनाव जाँच',
    subtitle: 'पत्ती की फोटो गुणवत्ता, 7-दिन का मौसम, फसल की अवस्था और खेत के लक्षणों को मिलाकर जोखिम बताता है।',
    photoLabel: 'पत्ती / पौधे की फोटो',
    takePhoto: 'फोटो खींचें',
    closeCamera: 'कैमरा बंद करें',
    phoneCamera: 'फ़ोन कैमरा खोलें',
    capture: 'कैप्चर करें',
    cancel: 'रद्द करें',
    cameraError: 'कैमरा उपलब्ध नहीं है या अनुमति बंद है। कृपया फ़ाइल चुनें का उपयोग करें।',
    noCamera: 'इस ब्राउज़र में लाइव कैमरा समर्थित नहीं है।',
    crop: 'फसल',
    stage: 'वृद्धि अवस्था',
    village: 'गाँव',
    plotId: 'खेत / प्लॉट ID',
    useLocation: 'मेरी लोकेशन लें (मौसम के लिए)',
    locLoading: 'लोकेशन ली जा रही है…',
    locDenied: 'लोकेशन अस्वीकार — डिफ़ॉल्ट निर्देशांक उपयोग होंगे।',
    locUnsupported: 'इस ब्राउज़र में लोकेशन समर्थित नहीं है।',
    observations: 'खेत में दिखे लक्षण',
    notesPlaceholder: 'वैकल्पिक टिप्पणी (जैसे खेत के किनारे से फैल रहा है)',
    analyze: 'जोखिम जाँचें',
    analyzing: 'जाँच हो रही है…',
    needPhoto: 'कृपया पहले पत्ती की फोटो अपलोड करें या खींचें।',
    failed: 'जाँच विफल रही।',
    risk: 'जोखिम',
    stress: 'तनाव',
    confidence: 'विश्वसनीयता',
    uncertainty: 'अनिश्चितता चिह्नित:',
    photoTip: 'फोटो सुझाव:',
    nextSteps: 'अगले जाँच कदम',
    ipmActions: 'सुरक्षित IPM उपाय',
    stages: { seedling: 'पौध अवस्था', vegetative: 'वानस्पतिक', flowering: 'फूल अवस्था', fruiting: 'फल अवस्था', grain_fill: 'दाना भराव', maturity: 'पकने की अवस्था' },
    obs: { spots: 'धब्बे', lesions: 'घाव / चकत्ते', powder: 'सफ़ेद पाउडर', insects: 'कीड़े', webbing: 'जाले', curling: 'पत्ती मुड़ना', spreading: 'फैल रहा है', wilting: 'मुरझाना', waterlogging: 'जलभराव', dry_soil: 'सूखी मिट्टी', uniform_yellowing: 'पूरी पत्ती पीली', tip_burn: 'किनारे जलना' },
  },
  te: {
    title: 'ప్రారంభ పంట ఒత్తిడి తనిఖీ',
    subtitle: 'ఆకు ఫోటో నాణ్యత, 7-రోజుల వాతావరణం, పంట దశ మరియు పొలం పరిశీలనలను కలిపి ప్రమాదాన్ని అంచనా వేస్తుంది.',
    photoLabel: 'ఆకు / మొక్క ఫోటో',
    takePhoto: 'ఫోటో తీయండి',
    closeCamera: 'కెమెరా మూయండి',
    phoneCamera: 'ఫోన్ కెమెరా',
    capture: 'క్యాప్చర్',
    cancel: 'రద్దు',
    cameraError: 'కెమెరా అనుమతి లేదు లేదా అందుబాటులో లేదు. దయచేసి ఫైల్ ఎంచుకోండి.',
    noCamera: 'ఈ బ్రౌజర్‌లో లైవ్ కెమెరా సపోర్ట్ లేదు.',
    crop: 'పంట',
    stage: 'పెరుగుదల దశ',
    village: 'గ్రామం',
    plotId: 'ప్లాట్ ID',
    useLocation: 'నా లొకేషన్ వాడండి (వాతావరణం కోసం)',
    locLoading: 'లొకేషన్ తీసుకుంటోంది…',
    locDenied: 'లొకేషన్ అనుమతి లేదు — డిఫాల్ట్ వివరాలు వాడుతోంది.',
    locUnsupported: 'ఈ బ్రౌజర్‌లో లొకేషన్ సపోర్ట్ లేదు.',
    observations: 'పొలంలో కనిపించిన లక్షణాలు',
    notesPlaceholder: 'ఐచ్ఛిక గమనికలు (ఉదా: పొలం అంచు నుండి వ్యాపిస్తోంది)',
    analyze: 'ప్రమాదం విశ్లేషించండి',
    analyzing: 'విశ్లేషిస్తోంది…',
    needPhoto: 'దయచేసి ముందుగా ఆకు ఫోటో అప్‌లోడ్ చేయండి లేదా తీయండి.',
    failed: 'తనిఖీ విఫలమైంది.',
    risk: 'ప్రమాదం',
    stress: 'ఒత్తిడి',
    confidence: 'ఖచ్చితత్వం',
    uncertainty: 'అనిశ్చితి గమనించబడింది:',
    photoTip: 'ఫోటో సూచన:',
    nextSteps: 'తదుపరి తనిఖీ దశలు',
    ipmActions: 'సురక్షిత IPM చర్యలు',
    stages: { seedling: 'నారు దశ', vegetative: 'పెరుగుదల దశ', flowering: 'పూత దశ', fruiting: 'కాయ దశ', grain_fill: 'గింజ నింపడం', maturity: 'కోత దశ' },
    obs: { spots: 'మచ్చలు', lesions: 'పుండ్లు / చారలు', powder: 'పొడి', insects: 'పురుగులు', webbing: 'గూడు / వల', curling: 'ముడత', spreading: 'వ్యాపిస్తోంది', wilting: 'వాడిపోవడం', waterlogging: 'నీరు నిలవడం', dry_soil: 'పొడి నేల', uniform_yellowing: 'మొత్తం పసుపు రంగు', tip_burn: 'కొసలు కాలడం' },
  },
  ta: {
    title: 'ஆரம்ப பயிர் அழுத்த பரிசோதனை',
    subtitle: 'இலைப் படத் தரம், 7-நாள் வானிலை, வளர்ச்சி நிலை மற்றும் வயல் அறிகுறிகளை இணைத்து அபாயத்தைக் கணக்கிடுகிறது.',
    photoLabel: 'இலை / செடி படம்',
    takePhoto: 'புகைப்படம் எடு',
    closeCamera: 'கேமராவை மூடு',
    phoneCamera: 'ஃபோன் கேமரா',
    capture: 'பிடி',
    cancel: 'ரத்து',
    cameraError: 'கேமரா அனுமதி மறுக்கப்பட்டது அல்லது இல்லை. கோப்பைத் தேர்ந்தெடுக்கவும்.',
    noCamera: 'இந்த உலாவியில் நேரடி கேமரா ஆதரவு இல்லை.',
    crop: 'பயிர்',
    stage: 'வளர்ச்சி நிலை',
    village: 'கிராமம்',
    plotId: 'நிலம் ID',
    useLocation: 'என் இருப்பிடத்தைப் பயன்படுத்து (வானிலைக்கு)',
    locLoading: 'இருப்பிடம் பெறுகிறது…',
    locDenied: 'இருப்பிடம் மறுக்கப்பட்டது — இயல்புநிலை பயன்படுத்தப்படும்.',
    locUnsupported: 'இந்த உலாவியில் இருப்பிட ஆதரவு இல்லை.',
    observations: 'வயல் அறிகுறிகள்',
    notesPlaceholder: 'கூடுதல் குறிப்புகள் (எ.கா. வயல் ஓரத்தில் பரவுகிறது)',
    analyze: 'அபாயத்தைக் கணக்கிடு',
    analyzing: 'ஆய்வு செய்கிறது…',
    needPhoto: 'முதலில் இலைப் படத்தைப் பதிவேற்றவும் அல்லது எடுக்கவும்.',
    failed: 'பரிசோதனை தோல்வியடைந்தது.',
    risk: 'அபாயம்',
    stress: 'அழுத்தம்',
    confidence: 'நம்பகத்தன்மை',
    uncertainty: 'நிச்சயமற்ற தன்மை:',
    photoTip: 'படக் குறிப்பு:',
    nextSteps: 'அடுத்த சரிபார்ப்பு படிகள்',
    ipmActions: 'பாதுகாப்பான IPM நடவடிக்கைகள்',
    stages: { seedling: 'நாற்று', vegetative: 'வளர்ச்சி', flowering: 'பூக்கும் நிலை', fruiting: 'காய்க்கும் நிலை', grain_fill: 'மணிப் பிடிப்பு', maturity: 'முதிர்ச்சி' },
    obs: { spots: 'புள்ளிகள்', lesions: 'காயங்கள்', powder: 'பொடி', insects: 'பூச்சிகள்', webbing: 'வலை', curling: 'சுருளல்', spreading: 'பரவுகிறது', wilting: 'வாடுதல்', waterlogging: 'நீர் தேக்கம்', dry_soil: 'வறண்ட மண்', uniform_yellowing: 'முழு மஞ்சள்', tip_burn: 'நுனி கருகல்' },
  },
  kn: {
    title: 'ಆರಂಭಿಕ ಬೆಳೆ ಒತ್ತಡ ಪರೀಕ್ಷೆ',
    subtitle: 'ಎಲೆ ಚಿತ್ರದ ಗುಣಮಟ್ಟ, 7-ದಿನದ ಹವಾಮಾನ, ಬೆಳವಣಿಗೆ ಹಂತ ಮತ್ತು ಹೊಲದ ಲಕ್ಷಣಗಳನ್ನು ಸೇರಿಸಿ ಅಪಾಯವನ್ನು ಅಂದಾಜಿಸುತ್ತದೆ.',
    photoLabel: 'ಎಲೆ / ಸಸಿ ಫೋಟೋ',
    takePhoto: 'ಫೋಟೋ ತೆಗೆಯಿರಿ',
    closeCamera: 'ಕ್ಯಾಮೆರಾ ಮುಚ್ಚಿ',
    phoneCamera: 'ಫೋನ್ ಕ್ಯಾಮೆರಾ',
    capture: 'ಕ್ಯಾಪ್ಚರ್',
    cancel: 'ರದ್ದು',
    cameraError: 'ಕ್ಯಾಮೆರಾ ಲಭ್ಯವಿಲ್ಲ ಅಥವಾ ಅನುಮತಿ ಇಲ್ಲ. ಫೈಲ್ ಆಯ್ಕೆಮಾಡಿ.',
    noCamera: 'ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಲೈವ್ ಕ್ಯಾಮೆರಾ ಬೆಂಬಲವಿಲ್ಲ.',
    crop: 'ಬೆಳೆ',
    stage: 'ಬೆಳವಣಿಗೆ ಹಂತ',
    village: 'ಗ್ರಾಮ',
    plotId: 'ಪ್ಲಾಟ್ ID',
    useLocation: 'ನನ್ನ ಸ್ಥಳ ಬಳಸಿ (ಹವಾಮಾನಕ್ಕೆ)',
    locLoading: 'ಸ್ಥಳ ಪಡೆಯುತ್ತಿದೆ…',
    locDenied: 'ಸ್ಥಳ ನಿರಾಕರಿಸಲಾಗಿದೆ — ಡೀಫಾಲ್ಟ್ ಬಳಸಲಾಗುತ್ತದೆ.',
    locUnsupported: 'ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಸ್ಥಳ ಬೆಂಬಲವಿಲ್ಲ.',
    observations: 'ಹೊಲದ ಲಕ್ಷಣಗಳು',
    notesPlaceholder: 'ಐಚ್ಛಿಕ ಟಿಪ್ಪಣಿ (ಉದಾ: ಹೊಲದ ಅಂಚಿನಲ್ಲಿ ಹರಡುತ್ತಿದೆ)',
    analyze: 'ಅಪಾಯ ವಿಶ್ಲೇಷಿಸಿ',
    analyzing: 'ವಿಶ್ಲೇಷಿಸುತ್ತಿದೆ…',
    needPhoto: 'ದಯವಿಟ್ಟು ಮೊದಲು ಎಲೆ ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ ಅಥವಾ ತೆಗೆಯಿರಿ.',
    failed: 'ಪರೀಕ್ಷೆ ವಿಫಲವಾಗಿದೆ.',
    risk: 'ಅಪಾಯ',
    stress: 'ಒತ್ತಡ',
    confidence: 'ವಿಶ್ವಾಸಾರ್ಹತೆ',
    uncertainty: 'ಅನಿಶ್ಚಿತತೆ:',
    photoTip: 'ಫೋಟೋ ಸಲಹೆ:',
    nextSteps: 'ಮುಂದಿನ ಪರಿಶೀಲನೆ ಹಂತಗಳು',
    ipmActions: 'ಸುರಕ್ಷಿತ IPM ಕ್ರಮಗಳು',
    stages: { seedling: 'ಸಸಿ ಹಂತ', vegetative: 'ಬೆಳವಣಿಗೆ', flowering: 'ಹೂವಿನ ಹಂತ', fruiting: 'ಕಾಯಿ ಹಂತ', grain_fill: 'ಕಾಳು ತುಂಬುವಿಕೆ', maturity: 'ಪಕ್ವತೆ' },
    obs: { spots: 'ಚುಕ್ಕೆಗಳು', lesions: 'ಗಾಯಗಳು', powder: 'ಪುಡಿ', insects: 'ಕೀಟಗಳು', webbing: 'ಜಾಲ', curling: 'ಮುದುಡುವಿಕೆ', spreading: 'ಹರಡುತ್ತಿದೆ', wilting: 'ಬಾಡುವಿಕೆ', waterlogging: 'ನೀರು ನಿಲ್ಲುವಿಕೆ', dry_soil: 'ಒಣ ಮಣ್ಣು', uniform_yellowing: 'ಸಂಪೂರ್ಣ ಹಳದಿ', tip_burn: 'ತುದಿ ಸುಡುವಿಕೆ' },
  },
  ml: {
    title: 'പ്രാരംഭ വിള സമ്മർദ്ദ പരിശോധന',
    subtitle: 'ഇല ചിത്രത്തിന്റെ ഗുണനിലവാരം, 7-ദിവസത്തെ കാലാവസ്ഥ, വളർച്ചാ ഘട്ടം, പാടത്തെ നിരീക്ഷണങ്ങൾ എന്നിവ ചേർത്ത് അപകടസാധ്യത വിലയിരുത്തുന്നു.',
    photoLabel: 'ഇല / ചെടി ഫോട്ടോ',
    takePhoto: 'ഫോട്ടോ എടുക്കുക',
    closeCamera: 'ക്യാമറ അടയ്ക്കുക',
    phoneCamera: 'ഫോൺ ക്യാമറ',
    capture: 'ക്യാപ്ചർ',
    cancel: 'റദ്ദാക്കുക',
    cameraError: 'ക്യാമറ ലഭ്യമല്ല അല്ലെങ്കിൽ അനുമതിയില്ല. ഫയൽ തിരഞ്ഞെടുക്കുക.',
    noCamera: 'ഈ ബ്രൗസറിൽ ലൈവ് ക്യാമറ പിന്തുണയില്ല.',
    crop: 'വിള',
    stage: 'വളർച്ചാ ഘട്ടം',
    village: 'ഗ്രാമം',
    plotId: 'പ്ലോട്ട് ID',
    useLocation: 'എന്റെ ലൊക്കേഷൻ ഉപയോഗിക്കുക (കാലാവസ്ഥയ്ക്ക്)',
    locLoading: 'ലൊക്കേഷൻ ലഭിക്കുന്നു…',
    locDenied: 'ലൊക്കേഷൻ നിരസിച്ചു — ഡിഫോൾട്ട് ഉപയോഗിക്കും.',
    locUnsupported: 'ഈ ബ്രൗസറിൽ ലൊക്കേഷൻ പിന്തുണയില്ല.',
    observations: 'പാടത്തെ ലക്ഷണങ്ങൾ',
    notesPlaceholder: 'ഐച്ഛിക കുറിപ്പ് (ഉദാ: പാടത്തിന്റെ അരികിൽ പടരുന്നു)',
    analyze: 'അപകടസാധ്യത പരിശോധിക്കുക',
    analyzing: 'പരിശോധിക്കുന്നു…',
    needPhoto: 'ദയവായി ആദ്യം ഇലയുടെ ഫോട്ടോ അപ്‌ലോഡ് ചെയ്യുക അല്ലെങ്കിൽ എടുക്കുക.',
    failed: 'പരിശോധന പരാജയപ്പെട്ടു.',
    risk: 'അപകടസാധ്യത',
    stress: 'സമ്മർദ്ദം',
    confidence: 'വിശ്വാസ്യത',
    uncertainty: 'അനിശ്ചിതത്വം:',
    photoTip: 'ഫോട്ടോ നിർദ്ദേശം:',
    nextSteps: 'അടുത്ത പരിശോധനാ ഘട്ടങ്ങൾ',
    ipmActions: 'സുരക്ഷിത IPM നടപടികൾ',
    stages: { seedling: 'തൈ ഘട്ടം', vegetative: 'വളർച്ചാ ഘട്ടം', flowering: 'പൂക്കൽ', fruiting: 'കായ്ക്കൽ', grain_fill: 'ധാന്യം നിറയൽ', maturity: 'വിളവെടുപ്പ് ഘട്ടം' },
    obs: { spots: 'പുള്ളികൾ', lesions: 'പാടുകൾ', powder: 'പൊടി', insects: 'കീടങ്ങൾ', webbing: 'വല', curling: 'ചുരുളൽ', spreading: 'പടരുന്നു', wilting: 'വാട്ടം', waterlogging: 'വെള്ളക്കെട്ട്', dry_soil: 'വരണ്ട മണ്ണ്', uniform_yellowing: 'മുഴുവൻ മഞ്ഞനിറം', tip_burn: 'അറ്റം കരിച്ചിൽ' },
  },
}

export default function LeafScreen({ language = 'en' }: { language?: LanguageCode }) {
  const t = UI[language] ?? UI.en
  const [crops, setCrops] = useState<CropItem[]>(FALLBACK_CROPS)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [crop, setCrop] = useState('rice')
  const [stage, setStage] = useState<string>('flowering')
  const [village, setVillage] = useState('Hyderabad North')
  const [plotId, setPlotId] = useState('PLOT-A1')
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null)
  const [locStatus, setLocStatus] = useState('')
  const [obs, setObs] = useState<string[]>([])
  const [notes, setNotes] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<RiskCase | null>(null)

  const [cameraOpen, setCameraOpen] = useState(false)
  const [cameraError, setCameraError] = useState<string | null>(null)
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)

  useEffect(() => {
    fetch('/api/crops')
      .then(r => (r.ok ? r.json() : null))
      .then(data => {
        if (Array.isArray(data?.crops) && data.crops.length > 0) {
          setCrops(data.crops)
          if (!data.crops.some((c: CropItem) => c.key === crop)) {
            setCrop(data.crops[0].key)
          }
        }
      })
      .catch(() => {})
    return () => {
      streamRef.current?.getTracks().forEach(track => track.stop())
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const stopCamera = () => {
    streamRef.current?.getTracks().forEach(track => track.stop())
    streamRef.current = null
    setCameraOpen(false)
  }

  const startCamera = async () => {
    setCameraError(null)
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError(t.noCamera)
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' } },
        audio: false,
      })
      streamRef.current = stream
      setCameraOpen(true)
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream
          videoRef.current.play().catch(() => {})
        }
      }, 50)
    } catch {
      setCameraError(t.cameraError)
    }
  }

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setLocStatus(t.locUnsupported)
      return
    }
    setLocStatus(t.locLoading)
    navigator.geolocation.getCurrentPosition(
      pos => {
        setCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude })
        setLocStatus(`${pos.coords.latitude.toFixed(3)}, ${pos.coords.longitude.toFixed(3)}`)
      },
      () => setLocStatus(t.locDenied),
      { timeout: 8000 },
    )
  }

  const toggleObs = (item: string) =>
    setObs(prev => (prev.includes(item) ? prev.filter(x => x !== item) : [...prev, item]))

  const onFile = (f: File | null) => {
    setFile(f)
    setResult(null)
    setError(null)
    setPreview(f ? URL.createObjectURL(f) : null)
  }

  const capturePhoto = () => {
    const video = videoRef.current
    const canvas = canvasRef.current
    if (!video || !canvas) return
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(
      blob => {
        if (!blob) return
        onFile(new File([blob], `leaf-${Date.now()}.jpg`, { type: 'image/jpeg' }))
        stopCamera()
      },
      'image/jpeg',
      0.92,
    )
  }

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!file) { setError(t.needPhoto); return }
    setLoading(true)
    setError(null)
    try {
      const fd = new FormData()
      fd.append('image', file)
      fd.append('crop', crop)
      fd.append('growth_stage', stage)
      fd.append('village', village)
      fd.append('plot_id', plotId)
      fd.append('observations', obs.join(','))
      fd.append('farmer_notes', notes)
      if (coords) {
        fd.append('lat', String(coords.lat))
        fd.append('lon', String(coords.lon))
      }
      const data = await api.screenCrop(fd)
      setResult(data)
    } catch (err: any) {
      setError(err?.message || t.failed)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">{t.title}</h1>
        <p className="text-sm text-gray-600">{t.subtitle}</p>
      </div>

      <form onSubmit={onSubmit} className="rounded-xl border bg-white p-5 shadow-sm space-y-4">
        <div className="grid sm:grid-cols-2 gap-4 items-start">
          <div className="space-y-3">
            <label className="block text-sm font-medium">
              {t.photoLabel}
              <input
                type="file"
                accept="image/*"
                onChange={e => onFile(e.target.files?.[0] ?? null)}
                className="mt-1 block w-full text-sm"
              />
            </label>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={cameraOpen ? stopCamera : startCamera}
                className="rounded-lg border border-emerald-700 px-3 py-1.5 text-sm font-medium text-emerald-700 hover:bg-emerald-50"
              >
                {cameraOpen ? t.closeCamera : t.takePhoto}
              </button>

              <label className="rounded-lg border px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50 cursor-pointer">
                {t.phoneCamera}
                <input
                  type="file"
                  accept="image/*"
                  capture="environment"
                  className="hidden"
                  onChange={e => onFile(e.target.files?.[0] ?? null)}
                />
              </label>
            </div>

            {cameraError && <p className="text-xs text-red-600">{cameraError}</p>}
          </div>

          {preview && !cameraOpen && (
            <img src={preview} alt="Leaf preview" className="h-32 w-full object-cover rounded-lg border" />
          )}
        </div>

        {cameraOpen && (
          <div className="rounded-xl border bg-black/5 p-3 space-y-2">
            <video ref={videoRef} autoPlay playsInline muted className="w-full max-w-md rounded-lg bg-black" />
            <canvas ref={canvasRef} className="hidden" />
            <div className="flex gap-2">
              <button
                type="button"
                onClick={capturePhoto}
                className="rounded-lg bg-emerald-700 px-4 py-1.5 text-sm font-medium text-white hover:bg-emerald-800"
              >
                {t.capture}
              </button>
              <button
                type="button"
                onClick={stopCamera}
                className="rounded-lg border px-4 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-100"
              >
                {t.cancel}
              </button>
            </div>
          </div>
        )}

        <div className="grid sm:grid-cols-4 gap-3">
          <label className="text-sm">
            {t.crop}
            <select value={crop} onChange={e => setCrop(e.target.value)} className="mt-1 w-full border rounded-lg px-2 py-1.5">
              {crops.map(c => (
                <option key={c.key} value={c.key}>
                  {c.names[language] || c.names.en || c.key}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            {t.stage}
            <select value={stage} onChange={e => setStage(e.target.value)} className="mt-1 w-full border rounded-lg px-2 py-1.5">
              {STAGES.map(s => <option key={s} value={s}>{t.stages[s]}</option>)}
            </select>
          </label>
          <label className="text-sm">
            {t.village}
            <input value={village} onChange={e => setVillage(e.target.value)} className="mt-1 w-full border rounded-lg px-2 py-1.5" />
          </label>
          <label className="text-sm">
            {t.plotId}
            <input value={plotId} onChange={e => setPlotId(e.target.value)} className="mt-1 w-full border rounded-lg px-2 py-1.5" />
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-gray-600">
          <button
            type="button"
            onClick={useMyLocation}
            className="rounded-lg border px-2.5 py-1 hover:bg-gray-50"
          >
            {t.useLocation}
          </button>
          {locStatus && <span>{locStatus}</span>}
        </div>

        <div className="space-y-2">
          <span className="text-sm font-medium">{t.observations}</span>
          <div className="flex flex-wrap gap-2">
            {OBS_OPTIONS.map(o => (
              <button
                key={o}
                type="button"
                onClick={() => toggleObs(o)}
                className={`px-3 py-1 rounded-full text-xs border ${
                  obs.includes(o) ? 'bg-emerald-700 text-white border-emerald-700' : 'bg-gray-50 text-gray-700'
                }`}
              >
                {t.obs[o]}
              </button>
            ))}
          </div>
        </div>

        <input
          placeholder={t.notesPlaceholder}
          value={notes}
          onChange={e => setNotes(e.target.value)}
          className="w-full border rounded-lg px-3 py-1.5 text-sm"
        />

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-emerald-700 text-white px-5 py-2 text-sm font-medium hover:bg-emerald-800 disabled:opacity-50"
        >
          {loading ? t.analyzing : t.analyze}
        </button>
      </form>

      {result && (
        <div className="rounded-xl border bg-white p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">
              #{result.id} · {result.crop} ({result.plot_id})
            </h2>
            <div className="flex flex-wrap gap-2 text-xs font-medium">
              <span className="px-2.5 py-0.5 rounded-full bg-gray-100">
                {t.risk}: {Math.round(result.risk_score * 100)}% ({result.risk_level})
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-gray-100">
                {t.stress}: {result.likely_stress_type}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-gray-100">
                {t.confidence}: {Math.round(result.confidence * 100)}%
              </span>
            </div>
          </div>

          {result.uncertainty_flag && (
            <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-sm text-amber-900">
              <strong>{t.uncertainty}</strong> {result.assessment.uncertainty_reasons.join(' ')}
            </div>
          )}

          {result.vision.needs_retake && (
            <p className="text-sm text-red-700">
              <strong>{t.photoTip}</strong> {result.vision.notes}
            </p>
          )}

          <div className="grid sm:grid-cols-2 gap-4 text-sm">
            <div>
              <h3 className="font-semibold mb-1">{t.nextSteps}</h3>
              <ul className="list-disc pl-5 space-y-1 text-gray-700">
                {result.assessment.next_verification_steps.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
            <div>
              <h3 className="font-semibold mb-1">{t.ipmActions}</h3>
              <ul className="list-disc pl-5 space-y-1 text-gray-700">
                {result.assessment.ipm_actions.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
          </div>

          <p className="text-xs text-gray-500">
            Weather ({result.assessment.weather.source}): {result.assessment.weather.avg_temp_c}°C,{' '}
            {result.assessment.weather.avg_humidity_pct}% humidity, {result.assessment.weather.total_rainfall_mm_7d} mm rain (7d).
          </p>
        </div>
      )}
    </div>
  )
}