# İzin ve kişisel veri

Bu araç gerçek bir kişinin görüntüsünü yapay zekâyla değiştirir. Aşağıdakiler hukuki görüş değildir; ilk gerçek
kullanımdan önce bir avukata danış.

## Üretimden önce

- [ ] Oyuncudan (veya yetkili temsilcisinden) **yazılı** izin alındı. Instagram'da fotoğrafı olması izin değildir.
- [ ] Kişi 18 yaşından büyük.
- [ ] İzin şunları açıkça söylüyor: yapay zekâ ile taslak görsel, BytePlus'a gönderim, süre, kimlerin göreceği.
- [ ] Görseller **yalnızca iç değerlendirme** için. Yayınlamak ayrı bir izin ister.
- [ ] Fotoğrafın telif hakkı (fotoğrafçı) ayrıca temizlendi.
- [ ] Ürün görsellerini kullanma hakkı var.

## KVKK: yurt dışına aktarım

Fotoğraflar BytePlus'ın Asya-Pasifik sunucusuna gider. Bu, yurt dışına kişisel veri aktarımıdır. Hangi hukuki
dayanağın ve sözleşmenin gerektiğini avukatın belirlemeli. BytePlus'ın gönderilen görselleri ne kadar sakladığını
sözleşmeden kontrol et; bu repo bunu doğrulamadı.

## `project.yaml` içinde

```yaml
consent:
  document: consent/oyuncu-a.pdf      # proje klasöründe olmalı
  signed_on: 2026-12-01
  expires_on: 2027-03-01
  adult: true
  scope: [ai_lookbook, byteplus_processing]
```

Kod belgenin var olduğunu ve tarihlerini kontrol eder. **Belgenin içeriğini okumaz**; doğruluğu sana aittir.

## İzin geri çekilirse

`lookbook revoke KLASÖR oyuncu-a --by "Ad Soyad"` fotoğrafı, üretilen görselleri ve o kişinin göründüğü dışa
aktarımları siler. Elle yapılacaklar: yedekler (OneDrive çöp kutusu dahil), başkasına gönderilmiş dosyalar,
BytePlus tarafındaki kopyalar ve `project.yaml`'daki kayıt. Kayıt defteri kişinin kimlik kodunu (id) tutmaya
devam eder; bu yüzden id olarak gerçek ad kullanma.
