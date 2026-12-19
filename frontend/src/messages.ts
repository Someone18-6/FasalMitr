// Farmer-facing messages in all seven languages, keyed by a CODE. The backend sends English text plus a machine-readable `reason`; the UI shows these instead, so a regional farmer
// never sees an English error. Wording is a careful first draft and still NEEDS REVIEW BY NATIVE SPEAKERS (see docs/LANGUAGE_SUPPORT.md).
import type { LanguageCode } from './lang'

export type MsgKey = 'notHeard' | 'wrongScript' | 'tooLong' | 'busy' | 'network' | 'server' | 'micBlocked' | 'noMic' | 'noRecorder' | 'generic' | 'fallbackBadge' | 'hearGreeting' | 'greetingBlocked'

/** Welcome greeting: static text, shown at once, never needs the LLM. Telugu and Hindi are the owner-supplied texts. */
export const WELCOME: Record<LanguageCode, string> = {
  en: 'Namaste! 🙏 How can I help you? Share any problems or questions about your crop with me.',
  hi: 'नमस्कार! 🙏 मैं आपकी क्या सहायता कर सकता हूँ? अपनी फसल से जुड़ी समस्याएँ या सवाल मुझे बताइए।',
  te: 'నమస్కారం! 🙏 మీకు ఏ విధంగా సహాయపడగలను? మీ పంటకు సంబంధించిన సమస్యలు లేదా సందేహాలను నాతో పంచుకోండి.',
  ta: 'வணக்கம்! 🙏 உங்களுக்கு நான் எப்படி உதவலாம்? உங்கள் பயிர் தொடர்பான பிரச்சனைகள் அல்லது சந்தேகங்களை என்னிடம் பகிருங்கள்.',
  kn: 'ನಮಸ್ಕಾರ! 🙏 ನಾನು ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ? ನಿಮ್ಮ ಬೆಳೆಗೆ ಸಂಬಂಧಿಸಿದ ಸಮಸ್ಯೆಗಳು ಅಥವಾ ಸಂದೇಹಗಳನ್ನು ನನ್ನೊಂದಿಗೆ ಹಂಚಿಕೊಳ್ಳಿ.',
  ml: 'നമസ്കാരം! 🙏 ഞാൻ നിങ്ങളെ എങ്ങനെ സഹായിക്കട്ടെ? നിങ്ങളുടെ വിളയുമായി ബന്ധപ്പെട്ട പ്രശ്നങ്ങളോ സംശയങ്ങളോ എന്നോട് പങ്കുവെക്കൂ.',
  pa: 'ਸਤ ਸ੍ਰੀ ਅਕਾਲ! 🙏 ਮੈਂ ਤੁਹਾਡੀ ਕੀ ਮਦਦ ਕਰ ਸਕਦਾ ਹਾਂ? ਆਪਣੀ ਫ਼ਸਲ ਨਾਲ ਜੁੜੀਆਂ ਸਮੱਸਿਆਵਾਂ ਜਾਂ ਸਵਾਲ ਮੇਰੇ ਨਾਲ ਸਾਂਝੇ ਕਰੋ।',
}

/** Signature closing, spoken and shown only after the farmer confirms the question was answered. Owner-supplied texts: do not edit. */
export const SIGNATURE: Record<LanguageCode, string> = {
  en: 'Annadaatha Sukheebhava 🙏', hi: 'अन्नदाता सुखीभव 🙏', te: 'అన్నదాత సుఖీభవ 🙏', ta: 'அன்னதாதா சுகீபவ 🙏', kn: 'ಅನ್ನದಾತ ಸುಖೀಭವ 🙏', ml: 'അന്നദാതാ സുഖീഭവ 🙏', pa: 'ਅੰਨਦਾਤਾ ਸੁਖੀਭਵ 🙏',
}
/** Yes / No answers to "did I answer your question?" (the server sends the same words as `closing_words`; this is the offline copy). */
export const YES_NO: Record<LanguageCode, { yes: string; no: string }> = {
  en: { yes: 'Yes', no: 'No' }, hi: { yes: 'हाँ', no: 'नहीं' }, te: { yes: 'అవును', no: 'కాదు' }, ta: { yes: 'ஆம்', no: 'இல்லை' }, kn: { yes: 'ಹೌದು', no: 'ಇಲ್ಲ' }, ml: { yes: 'അതെ', no: 'ഇല്ല' }, pa: { yes: 'ਹਾਂ', no: 'ਨਹੀਂ' },
}
/** Pre-generated clips shipped in /audio (made by scripts/pregen_static_audio.py). Missing files are fine: the player falls back to live synthesis. */
export const staticClip = (kind: 'welcome' | 'closing', language: LanguageCode) => `${import.meta.env.BASE_URL ?? '/'}audio/${kind}-${language}.wav`

/** The text sent to text-to-speech: emoji removed (a voice model may read them aloud, or fail on them). */
export const speakable = (s: string) => s.replace(/[\u{1F000}-\u{1FFFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, '').replace(/\s+/g, ' ').trim()

export const MSG: Record<LanguageCode, Record<MsgKey, string>> = {
  en: {
    notHeard: 'I could not hear any words. Please check your microphone, speak a little closer, and try again — or type your question.',
    wrongScript: 'I could not write down your speech in the language you selected, so I did not use it. Your language has not been changed. Please speak a little slower, or type your question.',
    tooLong: 'That recording is too long. Please ask one short question at a time.',
    busy: 'The speech service is busy. Please try again in a moment.',
    network: 'Cannot reach the server. Please check your internet connection and try again.',
    server: 'The service is temporarily unavailable. Please try again.',
    micBlocked: 'Microphone access is blocked. Please allow the microphone in your browser settings and try again.',
    noMic: 'No microphone was found on this device.',
    noRecorder: 'This browser cannot record audio. Please type your question instead.',
    generic: 'Something went wrong. Please try again.',
    fallbackBadge: 'Simple guidance — the AI assistant was not available for this answer.',
    hearGreeting: 'Listen to greeting',
    greetingBlocked: 'Your browser blocked automatic sound. Tap “Listen to greeting”.',
  },
  hi: {
    notHeard: 'मुझे कोई शब्द सुनाई नहीं दिए। कृपया माइक्रोफ़ोन जाँचें, थोड़ा पास से बोलें और फिर कोशिश करें — या अपना सवाल टाइप करें।',
    wrongScript: 'मैं आपकी बात आपकी चुनी हुई भाषा में नहीं लिख पाया, इसलिए उसका उपयोग नहीं किया। आपकी भाषा नहीं बदली गई है। कृपया थोड़ा धीरे बोलें या सवाल टाइप करें।',
    tooLong: 'रिकॉर्डिंग बहुत लंबी है। कृपया एक बार में एक छोटा सवाल पूछें।',
    busy: 'आवाज़ सेवा अभी व्यस्त है। कृपया थोड़ी देर बाद फिर कोशिश करें।',
    network: 'सर्वर से संपर्क नहीं हो पा रहा। कृपया इंटरनेट जाँचें और फिर कोशिश करें।',
    server: 'सेवा अभी उपलब्ध नहीं है। कृपया फिर कोशिश करें।',
    micBlocked: 'माइक्रोफ़ोन की अनुमति बंद है। कृपया ब्राउज़र सेटिंग में माइक्रोफ़ोन की अनुमति दें और फिर कोशिश करें।',
    noMic: 'इस डिवाइस पर कोई माइक्रोफ़ोन नहीं मिला।',
    noRecorder: 'यह ब्राउज़र रिकॉर्डिंग नहीं कर सकता। कृपया अपना सवाल टाइप करें।',
    generic: 'कुछ गड़बड़ हो गई। कृपया फिर कोशिश करें।',
    fallbackBadge: 'सरल मार्गदर्शन — इस उत्तर के लिए AI सहायक उपलब्ध नहीं था।',
    hearGreeting: 'अभिवादन सुनें',
    greetingBlocked: 'आपके ब्राउज़र ने अपने-आप आवाज़ रोक दी। “अभिवादन सुनें” दबाएँ।',
  },
  te: {
    notHeard: 'నాకు ఎలాంటి మాటలూ వినిపించలేదు. దయచేసి మైక్రోఫోన్ చూసుకుని, కొంచెం దగ్గరగా మాట్లాడి మళ్లీ ప్రయత్నించండి — లేదా మీ ప్రశ్నను టైప్ చేయండి.',
    wrongScript: 'మీరు ఎంచుకున్న భాషలో మీ మాటలను నేను రాయలేకపోయాను, అందుకే దాన్ని ఉపయోగించలేదు. మీ భాష మారలేదు. దయచేసి కొంచెం నెమ్మదిగా మాట్లాడండి లేదా ప్రశ్నను టైప్ చేయండి.',
    tooLong: 'రికార్డింగ్ చాలా పొడవుగా ఉంది. దయచేసి ఒకసారికి ఒక చిన్న ప్రశ్న అడగండి.',
    busy: 'వాయిస్ సేవ ఇప్పుడు బిజీగా ఉంది. కొద్దిసేపటి తర్వాత మళ్లీ ప్రయత్నించండి.',
    network: 'సర్వర్‌ను చేరుకోలేకపోతున్నాను. దయచేసి ఇంటర్నెట్ చూసుకుని మళ్లీ ప్రయత్నించండి.',
    server: 'సేవ ప్రస్తుతం అందుబాటులో లేదు. దయచేసి మళ్లీ ప్రయత్నించండి.',
    micBlocked: 'మైక్రోఫోన్ అనుమతి నిలిపివేయబడింది. దయచేసి బ్రౌజర్ సెట్టింగ్స్‌లో మైక్రోఫోన్‌ను అనుమతించి మళ్లీ ప్రయత్నించండి.',
    noMic: 'ఈ పరికరంలో మైక్రోఫోన్ కనిపించలేదు.',
    noRecorder: 'ఈ బ్రౌజర్ రికార్డ్ చేయలేదు. దయచేసి మీ ప్రశ్నను టైప్ చేయండి.',
    generic: 'ఏదో తప్పు జరిగింది. దయచేసి మళ్లీ ప్రయత్నించండి.',
    fallbackBadge: 'సరళమైన సలహా — ఈ సమాధానానికి AI సహాయకుడు అందుబాటులో లేడు.',
    hearGreeting: 'స్వాగతం వినండి',
    greetingBlocked: 'మీ బ్రౌజర్ ఆటోమేటిక్ శబ్దాన్ని ఆపింది. “స్వాగతం వినండి” నొక్కండి.',
  },
  ta: {
    notHeard: 'எந்த வார்த்தையும் எனக்குக் கேட்கவில்லை. மைக்ரோஃபோனைச் சரிபார்த்து, சற்று அருகில் பேசி மீண்டும் முயலுங்கள் — அல்லது உங்கள் கேள்வியைத் தட்டச்சு செய்யுங்கள்.',
    wrongScript: 'நீங்கள் தேர்ந்தெடுத்த மொழியில் உங்கள் பேச்சை என்னால் எழுத முடியவில்லை, அதனால் அதைப் பயன்படுத்தவில்லை. உங்கள் மொழி மாற்றப்படவில்லை. சற்று மெதுவாகப் பேசுங்கள் அல்லது கேள்வியைத் தட்டச்சு செய்யுங்கள்.',
    tooLong: 'பதிவு மிக நீளமாக உள்ளது. ஒரு நேரத்தில் ஒரு சிறிய கேள்வி மட்டும் கேளுங்கள்.',
    busy: 'குரல் சேவை இப்போது பிஸியாக உள்ளது. சிறிது நேரம் கழித்து மீண்டும் முயலுங்கள்.',
    network: 'சர்வரை அடைய முடியவில்லை. இணைய இணைப்பைச் சரிபார்த்து மீண்டும் முயலுங்கள்.',
    server: 'சேவை தற்போது கிடைக்கவில்லை. மீண்டும் முயலுங்கள்.',
    micBlocked: 'மைக்ரோஃபோன் அனுமதி தடுக்கப்பட்டுள்ளது. உலாவி அமைப்புகளில் மைக்ரோஃபோனை அனுமதித்து மீண்டும் முயலுங்கள்.',
    noMic: 'இந்தச் சாதனத்தில் மைக்ரோஃபோன் இல்லை.',
    noRecorder: 'இந்த உலாவியால் பதிவு செய்ய முடியாது. உங்கள் கேள்வியைத் தட்டச்சு செய்யுங்கள்.',
    generic: 'ஏதோ தவறு நடந்தது. மீண்டும் முயலுங்கள்.',
    fallbackBadge: 'எளிய வழிகாட்டல் — இந்தப் பதிலுக்கு AI உதவியாளர் கிடைக்கவில்லை.',
    hearGreeting: 'வரவேற்பைக் கேளுங்கள்',
    greetingBlocked: 'உங்கள் உலாவி தானியங்கி ஒலியைத் தடுத்தது. “வரவேற்பைக் கேளுங்கள்” என்பதைத் தட்டவும்.',
  },
  kn: {
    notHeard: 'ನನಗೆ ಯಾವುದೇ ಮಾತು ಕೇಳಿಸಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮೈಕ್ರೊಫೋನ್ ಪರಿಶೀಲಿಸಿ, ಸ್ವಲ್ಪ ಹತ್ತಿರ ಮಾತನಾಡಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ — ಅಥವಾ ನಿಮ್ಮ ಪ್ರಶ್ನೆಯನ್ನು ಟೈಪ್ ಮಾಡಿ.',
    wrongScript: 'ನೀವು ಆಯ್ಕೆ ಮಾಡಿದ ಭಾಷೆಯಲ್ಲಿ ನಿಮ್ಮ ಮಾತನ್ನು ಬರೆಯಲು ನನಗೆ ಆಗಲಿಲ್ಲ, ಆದ್ದರಿಂದ ಅದನ್ನು ಬಳಸಿಲ್ಲ. ನಿಮ್ಮ ಭಾಷೆ ಬದಲಾಗಿಲ್ಲ. ದಯವಿಟ್ಟು ಸ್ವಲ್ಪ ನಿಧಾನವಾಗಿ ಮಾತನಾಡಿ ಅಥವಾ ಪ್ರಶ್ನೆಯನ್ನು ಟೈಪ್ ಮಾಡಿ.',
    tooLong: 'ರೆಕಾರ್ಡಿಂಗ್ ತುಂಬಾ ಉದ್ದವಾಗಿದೆ. ದಯವಿಟ್ಟು ಒಮ್ಮೆಗೆ ಒಂದು ಚಿಕ್ಕ ಪ್ರಶ್ನೆ ಕೇಳಿ.',
    busy: 'ಧ್ವನಿ ಸೇವೆ ಈಗ ಬ್ಯುಸಿಯಾಗಿದೆ. ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
    network: 'ಸರ್ವರ್ ತಲುಪಲು ಆಗುತ್ತಿಲ್ಲ. ದಯವಿಟ್ಟು ಇಂಟರ್ನೆಟ್ ಪರಿಶೀಲಿಸಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
    server: 'ಸೇವೆ ಸದ್ಯ ಲಭ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
    micBlocked: 'ಮೈಕ್ರೊಫೋನ್ ಅನುಮತಿ ನಿರ್ಬಂಧಿಸಲಾಗಿದೆ. ದಯವಿಟ್ಟು ಬ್ರೌಸರ್ ಸೆಟ್ಟಿಂಗ್‌ಗಳಲ್ಲಿ ಮೈಕ್ರೊಫೋನ್ ಅನುಮತಿಸಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
    noMic: 'ಈ ಸಾಧನದಲ್ಲಿ ಮೈಕ್ರೊಫೋನ್ ಕಂಡುಬಂದಿಲ್ಲ.',
    noRecorder: 'ಈ ಬ್ರೌಸರ್ ರೆಕಾರ್ಡ್ ಮಾಡಲು ಸಾಧ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ನಿಮ್ಮ ಪ್ರಶ್ನೆಯನ್ನು ಟೈಪ್ ಮಾಡಿ.',
    generic: 'ಏನೋ ತಪ್ಪಾಯಿತು. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
    fallbackBadge: 'ಸರಳ ಮಾರ್ಗದರ್ಶನ — ಈ ಉತ್ತರಕ್ಕೆ AI ಸಹಾಯಕ ಲಭ್ಯವಿರಲಿಲ್ಲ.',
    hearGreeting: 'ಸ್ವಾಗತ ಕೇಳಿ',
    greetingBlocked: 'ನಿಮ್ಮ ಬ್ರೌಸರ್ ಸ್ವಯಂಚಾಲಿತ ಧ್ವನಿಯನ್ನು ತಡೆಯಿತು. “ಸ್ವಾಗತ ಕೇಳಿ” ಒತ್ತಿ.',
  },
  ml: {
    notHeard: 'എനിക്ക് ഒരു വാക്കും കേൾക്കാനായില്ല. മൈക്രോഫോൺ പരിശോധിച്ച്, അൽപ്പം അടുത്തുനിന്ന് സംസാരിച്ച് വീണ്ടും ശ്രമിക്കൂ — അല്ലെങ്കിൽ ചോദ്യം ടൈപ്പ് ചെയ്യൂ.',
    wrongScript: 'നിങ്ങൾ തിരഞ്ഞെടുത്ത ഭാഷയിൽ നിങ്ങളുടെ സംസാരം എഴുതാൻ എനിക്കായില്ല, അതിനാൽ അത് ഉപയോഗിച്ചില്ല. നിങ്ങളുടെ ഭാഷ മാറ്റിയിട്ടില്ല. അൽപ്പം പതുക്കെ സംസാരിക്കൂ, അല്ലെങ്കിൽ ചോദ്യം ടൈപ്പ് ചെയ്യൂ.',
    tooLong: 'റെക്കോർഡിംഗ് വളരെ നീണ്ടതാണ്. ഒരു സമയം ഒരു ചെറിയ ചോദ്യം മാത്രം ചോദിക്കൂ.',
    busy: 'ശബ്ദ സേവനം ഇപ്പോൾ തിരക്കിലാണ്. അൽപ്പം കഴിഞ്ഞ് വീണ്ടും ശ്രമിക്കൂ.',
    network: 'സെർവറിലേക്ക് എത്താൻ കഴിയുന്നില്ല. ഇന്റർനെറ്റ് പരിശോധിച്ച് വീണ്ടും ശ്രമിക്കൂ.',
    server: 'സേവനം ഇപ്പോൾ ലഭ്യമല്ല. വീണ്ടും ശ്രമിക്കൂ.',
    micBlocked: 'മൈക്രോഫോൺ അനുമതി തടഞ്ഞിരിക്കുന്നു. ബ്രൗസർ ക്രമീകരണത്തിൽ മൈക്രോഫോൺ അനുവദിച്ച് വീണ്ടും ശ്രമിക്കൂ.',
    noMic: 'ഈ ഉപകരണത്തിൽ മൈക്രോഫോൺ കണ്ടില്ല.',
    noRecorder: 'ഈ ബ്രൗസറിന് റെക്കോർഡ് ചെയ്യാൻ കഴിയില്ല. ദയവായി ചോദ്യം ടൈപ്പ് ചെയ്യൂ.',
    generic: 'എന്തോ തെറ്റ് സംഭവിച്ചു. വീണ്ടും ശ്രമിക്കൂ.',
    fallbackBadge: 'ലളിതമായ മാർഗ്ഗനിർദ്ദേശം — ഈ മറുപടിക്ക് AI സഹായി ലഭ്യമായിരുന്നില്ല.',
    hearGreeting: 'സ്വാഗതം കേൾക്കൂ',
    greetingBlocked: 'നിങ്ങളുടെ ബ്രൗസർ സ്വയം ശബ്ദം തടഞ്ഞു. “സ്വാഗതം കേൾക്കൂ” അമർത്തൂ.',
  },
  pa: {
    notHeard: 'ਮੈਨੂੰ ਕੋਈ ਸ਼ਬਦ ਸੁਣਾਈ ਨਹੀਂ ਦਿੱਤੇ। ਕਿਰਪਾ ਕਰਕੇ ਮਾਈਕ੍ਰੋਫ਼ੋਨ ਜਾਂਚੋ, ਥੋੜ੍ਹਾ ਨੇੜੇ ਹੋ ਕੇ ਬੋਲੋ ਅਤੇ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ — ਜਾਂ ਆਪਣਾ ਸਵਾਲ ਟਾਈਪ ਕਰੋ।',
    wrongScript: 'ਮੈਂ ਤੁਹਾਡੀ ਗੱਲ ਤੁਹਾਡੀ ਚੁਣੀ ਹੋਈ ਭਾਸ਼ਾ ਵਿੱਚ ਨਹੀਂ ਲਿਖ ਸਕਿਆ, ਇਸ ਲਈ ਉਸ ਦੀ ਵਰਤੋਂ ਨਹੀਂ ਕੀਤੀ। ਤੁਹਾਡੀ ਭਾਸ਼ਾ ਨਹੀਂ ਬਦਲੀ ਗਈ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਥੋੜ੍ਹਾ ਹੌਲੀ ਬੋਲੋ ਜਾਂ ਸਵਾਲ ਟਾਈਪ ਕਰੋ।',
    tooLong: 'ਰਿਕਾਰਡਿੰਗ ਬਹੁਤ ਲੰਬੀ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਇੱਕ ਵਾਰ ਵਿੱਚ ਇੱਕ ਛੋਟਾ ਸਵਾਲ ਪੁੱਛੋ।',
    busy: 'ਆਵਾਜ਼ ਸੇਵਾ ਇਸ ਵੇਲੇ ਰੁੱਝੀ ਹੋਈ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਥੋੜ੍ਹੀ ਦੇਰ ਬਾਅਦ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।',
    network: 'ਸਰਵਰ ਨਾਲ ਸੰਪਰਕ ਨਹੀਂ ਹੋ ਰਿਹਾ। ਕਿਰਪਾ ਕਰਕੇ ਇੰਟਰਨੈੱਟ ਜਾਂਚੋ ਅਤੇ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।',
    server: 'ਸੇਵਾ ਇਸ ਵੇਲੇ ਉਪਲਬਧ ਨਹੀਂ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।',
    micBlocked: 'ਮਾਈਕ੍ਰੋਫ਼ੋਨ ਦੀ ਇਜਾਜ਼ਤ ਬੰਦ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਬ੍ਰਾਊਜ਼ਰ ਸੈਟਿੰਗਾਂ ਵਿੱਚ ਮਾਈਕ੍ਰੋਫ਼ੋਨ ਦੀ ਇਜਾਜ਼ਤ ਦਿਓ ਅਤੇ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।',
    noMic: 'ਇਸ ਡਿਵਾਈਸ ਉੱਤੇ ਕੋਈ ਮਾਈਕ੍ਰੋਫ਼ੋਨ ਨਹੀਂ ਮਿਲਿਆ।',
    noRecorder: 'ਇਹ ਬ੍ਰਾਊਜ਼ਰ ਰਿਕਾਰਡਿੰਗ ਨਹੀਂ ਕਰ ਸਕਦਾ। ਕਿਰਪਾ ਕਰਕੇ ਆਪਣਾ ਸਵਾਲ ਟਾਈਪ ਕਰੋ।',
    generic: 'ਕੁਝ ਗਲਤ ਹੋ ਗਿਆ। ਕਿਰਪਾ ਕਰਕੇ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।',
    fallbackBadge: 'ਸਰਲ ਮਾਰਗਦਰਸ਼ਨ — ਇਸ ਜਵਾਬ ਲਈ AI ਸਹਾਇਕ ਉਪਲਬਧ ਨਹੀਂ ਸੀ।',
    hearGreeting: 'ਸਵਾਗਤ ਸੁਣੋ',
    greetingBlocked: 'ਤੁਹਾਡੇ ਬ੍ਰਾਊਜ਼ਰ ਨੇ ਆਪਣੇ-ਆਪ ਆਵਾਜ਼ ਰੋਕ ਦਿੱਤੀ ਹੈ। “ਸਵਾਗਤ ਸੁਣੋ” ਦਬਾਓ।',
  },
}

/** Server `reason` codes from /api/transcribe -> message key. */
export const REASON_KEY: Record<string, MsgKey> = { empty: 'notHeard', too_short: 'notHeard', silence: 'notHeard', no_speech: 'notHeard', wrong_script: 'wrongScript', too_long: 'tooLong', language_uncertain: 'wrongScript' }

/** A code-carrying error: the UI turns `code` into the farmer's language. */
export class CodedError extends Error { constructor(public code: MsgKey, msg?: string) { super(msg ?? code) } }

export function msg(language: LanguageCode, key: string | null | undefined, fallback?: string): string {
  const table = MSG[language] as Record<string, string>
  return (key && table[key]) || fallback || table.generic
}