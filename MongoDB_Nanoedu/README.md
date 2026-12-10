# MongoDB: справочник городов `nanoedu`

## Источник и модель данных

Источник — [учебная база `nanoedu.db`](https://github.com/junaart/ForStudents/blob/a64a26b74b3028c3d60b66eb1f8bd980749faf8e/nanoedu.db) из материалов курса. Файл фиксирован по SHA-256: `2a42ac2b11865d9f3ee55878383da7b6c0684a2f9e32822bf017f465acaf2ba4`. В нём 9 федеральных округов, 85 регионов и 1113 городов.

Таблицы связаны ключами `sp_region.sp_fo_id → sp_fo.id` и `sp_city.sp_region_id → sp_region.id`. Скрипт создаёт в `nanoedu.mytable` один документ на город:

```json
{
  "_id": 1,
  "fo": { "id": 8, "name": "Южный" },
  "region": { "id": 78, "name": "Адыгея" },
  "city": { "id": 1, "name": "Адыгейск" }
}
```

Перед записью проверяются все связи и количество строк. После записи MongoDB сверяется со всеми 1113 исходными документами. Повторный запуск с теми же данными допустим; при другом содержимом коллекции импорт останавливается.

## Выполнение

[GitHub Actions](../.github/workflows/mongodb_nanoedu.yml) загружает проверенный файл, запускает `mongo:8.0`, импортирует таблицы и выполняет запрос через `mongosh`. Результат сохраняется в [полном списке городов](central_cities.txt) и [скриншоте терминала](screenshot.png). Скриншот показывает начало списка и общее число; текстовый файл содержит все 312 городов. Для сдачи подготовлен [краткий отчёт Word](Отчёт_Бреева_MongoDB.docx).

Для запуска на собственном Ubuntu сервере (порт MongoDB доступен только локально):

```bash
sudo apt-get update && sudo apt-get install -y docker.io python3 python3-venv
sudo systemctl enable --now docker
sudo docker run -d --name mongodb -p 127.0.0.1:27017:27017 \
  -v mongodb_data:/data/db --restart unless-stopped mongo:8.0
python3 -m venv .venv
.venv/bin/python -m pip install -r MongoDB_Nanoedu/requirements.txt
curl --fail --location \
  'https://raw.githubusercontent.com/junaart/ForStudents/a64a26b74b3028c3d60b66eb1f8bd980749faf8e/nanoedu.db' \
  --output /tmp/nanoedu.db
echo '2a42ac2b11865d9f3ee55878383da7b6c0684a2f9e32822bf017f465acaf2ba4  /tmp/nanoedu.db' | sha256sum --check
.venv/bin/python MongoDB_Nanoedu/import_nanoedu.py /tmp/nanoedu.db
sudo docker cp MongoDB_Nanoedu/query_central.js mongodb:/tmp/query_central.js
sudo docker exec mongodb mongosh --quiet --file /tmp/query_central.js
```

## Запрос всех городов Центрального ФО

```javascript
db.getSiblingDB("nanoedu").mytable
  .find(
    { "fo.name": "Центральный" },
    { _id: 0, "region.name": 1, "city.name": 1 }
  )
  .sort({ "region.name": 1, "city.name": 1 });
```

В исходной базе Центральному ФО соответствуют **18 регионов и 312 городов**. Для вывода всех строк с нумерацией используется [query_central.js](query_central.js).
