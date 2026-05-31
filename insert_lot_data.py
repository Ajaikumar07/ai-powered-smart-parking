import os
from pymongo import MongoClient
from dotenv import load_dotenv
load_dotenv()

client = MongoClient(os.getenv("MONGO_URI"))
db=client[os.getenv("MONGO_CLIENT")]
lots=db["lots"]
users_collection=db["users"]

lots_slots = {"1":20, "2":15, "3":18}
lots_location = {"1":"A2B Restaurant, Chrompet", "2":"Pothys, T. Nagar", "3":"Jeyachandiran, Tambaram"}
created = 0;skipped = 0

for lot, slot in lots_slots.items():
    for s in range(1, slot + 1):
        filter_doc = {"lot": str(lot), "slot": str(s)}
        doc_on_insert = {
                "lot": str(lot),
                "slot": str(s),
                "location": lots_location[str(lot)]
        }
        result = lots.update_one(
                filter_doc,
                {"$setOnInsert": doc_on_insert},
                upsert=True
        )
        if getattr(result, "upserted_id", None):
            created+=1
        else:
            skipped+=1
            
doc_on_insert = {
    "name":"scanner1",
    "email":"scan@gmail.com",
    "number":"1234567891",
    "password":"$2b$12$jrdcpxW32b4l/2A9PGC9Wuydj5.ZMoHg3iRuB.6sxJXHxmIq00RRW",#1234 is password
    "scanner":True
}
result = users_collection.update_one(
    {"name":"scan@gmail.com"},
    {"$setOnInsert": doc_on_insert},
    upsert=True
)
print(f"Created: {created}, Already existed: {skipped}")
client.close()