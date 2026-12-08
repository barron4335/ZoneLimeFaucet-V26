"""
Örnek Gmail'leri veritabanına ekler.
Gerçek hesaplarınızı buraya yazıp çalıştırın:
  python seed_example.py
"""
from database import init_db, add_accounts_bulk

init_db()

# BURAYA kendi Gmail listeni koy
ornek_mailler = [
    # "ornek1@gmail.com",
    # "ornek2@gmail.com",
]

if not ornek_mailler:
    print("Örnek liste boş. seed_example.py dosyasını açıp Gmail'leri ekle.")
else:
    n = add_accounts_bulk(ornek_mailler)
    print(f"{n} hesap eklendi.")
