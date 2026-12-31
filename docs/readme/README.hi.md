<p align="center">
  <img src="../../assets/readme/hero.svg" width="100%"
       alt="Cairensus — लोकल-फर्स्ट, रीड-ऑनली और तटस्थ कोडनाम आधारित बहु-मॉडल ऑडिट, योजना और प्लेबुक इंजन">
</p>

<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="./README.tr.md">Türkçe</a> ·
  <a href="./README.fr.md">Français</a> ·
  <a href="./README.de.md">Deutsch</a> ·
  <a href="./README.sv.md">Svenska</a> ·
  <a href="./README.ru.md">Русский</a> ·
  <a href="./README.zh.md">中文</a> ·
  <a href="./README.hi.md"><b>हिन्दी</b></a>
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <a href="../../LICENSE"><img alt="License CC BY-NC 4.0" src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-6b655c?style=flat-square"></a>
</p>

**Cairensus** एक **local-first**, **रीड-ऑनली** और **तटस्थ कोडनाम** आधारित बहु-मॉडल कोड ऑडिट, कार्ययोजना और प्रोजेक्ट प्लेबुक (`SKILL.md`) ऑर्केस्ट्रेशन प्लेटफ़ॉर्म है जो साझा **Blackboard** पर सर्वसम्मति से परिणाम बनाता है।

<p align="center">
  <img src="../../assets/readme/architecture.svg" width="100%"
       alt="तीन-चरणीय Blackboard सर्वसम्मति पाइपलाइन">
</p>

## मुख्य विशेषताएँ

- **सख्त रीड-ऑनली सुरक्षा:** लक्ष्य रिपॉजिटरी में कोई फ़ाइल नहीं लिखी जाती; `.md`, `.planning/` और लॉग फ़ाइलें स्वतः बाहर रखी जाती हैं।
- **सख्त सर्वसम्मति गेट और पूर्ण स्वीकृति:** किसी भी `DISAGREE` आइटम पर स्वतः संश्लेषण रुक जाता है (`deadlock_review`)।
- **सत्र के बीच टीम नियंत्रण:** कोटा समाप्त होने पर किसी मॉडल को पिछले परिणाम खोए बिना निष्क्रिय/पुनः सक्रिय करें।
- **लाइव कंसोल और टेलीमेट्री:** टूल कॉल, टोकन उपयोग, कॉन्टेक्स्ट भराव (`0–100%`), कोटा और चरण-वार टाइमर।
- **8 भाषाओं में Web UI:** English, Türkçe, Français, Deutsch, Svenska, Русский, 中文 और हिन्दी।

## त्वरित शुरुआत

```powershell
uv sync
pnpm --dir web install
pnpm --dir web run build
uv tool install --force --editable .
cairensus
```

## लाइसेंस और उद्धरण

यह प्रोजेक्ट **[CC BY-NC 4.0](../../LICENSE)** लाइसेंस के अंतर्गत है: **गैर-व्यावसायिक** अनुसंधान और शैक्षणिक उपयोग की अनुमति है, लेकिन **Cairensus (`mberkanbicer`, `https://github.com/mberkanbicer/cairansus`) को श्रेय देना अनिवार्य** है। उद्धरण के लिए [`CITATION.cff`](../../CITATION.cff) देखें।
