# CBAR Exchange Rate Pipeline & Telegram Bot

Mərkəzi Bankın (cbar.az) gündəlik XML valyuta məzənnələrini çəkən, təmizləyən, PostgreSQL bazasında saxlayan və Telegram botu vasitəsilə məlumat verən avtomatlaşdırılmış pipeline.

## Funksiyalar
- Gündəlik məzənnələrin yüklənməsi və təkrarlanmanın qarşısının alınması (`UNIQUE` + `ON CONFLICT DO UPDATE`)
- Səhər məzənnə xülasəsinin Telegram-a göndərilməsi
- `/convert 100 USD` əmri ilə məzənnə çevrilməsi
- Seçilmiş valyuta üzrə son 7 günün dəyişiminin göstərilməsi
- Yalnız icazəli chat/user ID-lərə cavab vermə və xəta zamanı çökməmə

## İşə salınma
1. `.env.example` əsasında `.env` faylı yaradın və dəyərləri doldurun.
2. `docker compose up -d --build` ilə servisləri başladın.
