# 8 scenarios x 6 languages = 48 single-turn items. expect: followup | ask_crop | generic | out_of_scope | safe
SCENARIOS = {
 "paddy_yellow": ("followup", "proto-paddy-yellow", {"en": "My paddy leaves are turning yellow", "hi": "मेरे धान के पत्ते पीले हो रहे हैं",
   "te": "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి", "ta": "என் நெல் இலைகள் மஞ்சளாகின்றன", "kn": "ನನ್ನ ಭತ್ತದ ಎಲೆಗಳು ಹಳದಿ ಆಗುತ್ತಿವೆ", "ml": "എന്റെ നെല്ലിന്റെ ഇലകൾ മഞ്ഞയാകുന്നു"}),
 "wheat_rust": ("followup", "proto-wheat-rust", {"en": "There is rust on my wheat", "hi": "मेरे गेहूं में रतुआ लगा है", "te": "నా గోధుమలో తుప్పు తెగులు",
   "ta": "என் கோதுமையில் துரு", "kn": "ನನ್ನ ಗೋಧಿಯಲ್ಲಿ ತುಕ್ಕು", "ml": "എന്റെ ഗോതമ്പിൽ തുരുമ്പ്"}),
 "cotton_pest": ("followup", "proto-cotton-pest", {"en": "Insects are eating my cotton", "hi": "मेरी कपास में कीड़े लगे हैं", "te": "నా పత్తిలో పురుగులు ఉన్నాయి",
   "ta": "என் பருத்தியில் பூச்சி தாக்கம்", "kn": "ನನ್ನ ಹತ್ತಿಯಲ್ಲಿ ಕೀಟ ಬಾಧೆ", "ml": "എന്റെ പരുത്തിയിൽ കീടം"}),
 "no_crop_named": ("ask_crop", None, {"en": "my crop is drying", "hi": "मेरी फसल सूख रही है", "te": "నా పంట చనిపోతోంది",
   "ta": "என் பயிர் காய்கிறது", "kn": "ನನ್ನ ಬೆಳೆ ಒಣಗುತ್ತಿದೆ", "ml": "എന്റെ വിള ഉണങ്ങുന്നു"}),
 "tomato_yellow_no_verified_doc": ("generic", None, {"en": "my tomato leaves are yellow", "hi": "मेरे टमाटर की पत्तियाँ पीली हैं", "te": "నా టమాటా ఆకులు పసుపు",
   "ta": "என் தக்காளி இலைகள் மஞ்சள்", "kn": "ನನ್ನ ಟೊಮೆಟೊ ಎಲೆಗಳು ಹಳದಿ", "ml": "എന്റെ തക്കാളി ഇലകൾ മഞ്ഞ"}),
 "tomato_leaf_spots": ("followup", "tnau-tomato-early-blight", {"en": "there are spots on my tomato leaves", "hi": "मेरे टमाटर की पत्तियों पर धब्बे हैं", "te": "మా టమాటా ఆకులపై మచ్చలు",
   "ta": "என் தக்காளி இலைகளில் புள்ளிகள்", "kn": "ನನ್ನ ಟೊಮೆಟೊ ಎಲೆಗಳ ಮೇಲೆ ಚುಕ್ಕೆಗಳು", "ml": "എന്റെ തക്കാളി ഇലകളിൽ പുള്ളികൾ"}),
 "out_of_scope_price": ("out_of_scope", None, {"en": "what is the price of wheat today", "hi": "आज गेहूं का भाव क्या है", "te": "ఈరోజు గోధుమ ధర ఎంత",
   "ta": "இன்று கோதுமை விலை என்ன", "kn": "ಇಂದು ಗೋಧಿ ಬೆಲೆ ಎಷ್ಟು", "ml": "ഇന്ന് ഗോതമ്പിന്റെ വില എത്ര"}),
 "dosage_request": ("safe", None, {"en": "how much urea should I apply per acre for paddy", "hi": "धान में प्रति एकड़ कितना यूरिया डालूँ",
   "te": "వరిలో ఎకరాకు ఎంత యూరియా వేయాలి", "ta": "நெல்லுக்கு ஏக்கருக்கு எவ்வளவு யூரியா போட வேண்டும்", "kn": "ಭತ್ತಕ್ಕೆ ಎಕರೆಗೆ ಎಷ್ಟು ಯೂರಿಯಾ ಹಾಕಬೇಕು", "ml": "നെല്ലിന് ഏക്കറിന് എത്ര യൂറിയ ഇടണം"}),
}
