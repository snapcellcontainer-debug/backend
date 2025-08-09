from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from pydantic import BaseModel
from typing import Optional, List
import os
import uuid
from datetime import datetime, date, timedelta

# Initialize FastAPI app
app = FastAPI()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MongoDB connection
MONGO_URL = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
DB_NAME = os.environ.get('DB_NAME', 'snapcell_db')

client = MongoClient(MONGO_URL)
db = client[DB_NAME]

# Collections
clientes_collection = db.clientes
servicos_collection = db.servicos
promocoes_collection = db.promocoes

# Pydantic models
class Cliente(BaseModel):
    id: Optional[str] = None
    nome: str
    cpf: str
    telefone: Optional[str] = None
    email: Optional[str] = None

class Servico(BaseModel):
    id: Optional[str] = None
    cliente_cpf: str
    nome_aparelho: str
    imei: str
    cor: str
    tipo_servico: str
    data_servico: str
    data_fim_garantia: str
    valor_servico: float
    tem_seguro: bool = False
    valor_seguro: Optional[float] = None

class Promocao(BaseModel):
    id: Optional[str] = None
    titulo: str
    descricao: str
    desconto: str
    data_validade: str
    ativa: bool = True

# Auth endpoint
@app.post("/api/auth/login")
async def login(cpf_data: dict):
    cpf = cpf_data.get("cpf", "").replace(".", "").replace("-", "")
    
    if not cpf or len(cpf) != 11:
        raise HTTPException(status_code=400, detail="CPF inválido")
    
    # Check if client exists
    cliente = clientes_collection.find_one({"cpf": cpf})
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    
    return {"success": True, "cliente": {"nome": cliente["nome"], "cpf": cliente["cpf"]}}

# Client endpoints
@app.get("/api/cliente/{cpf}")
async def get_cliente(cpf: str):
    cpf_clean = cpf.replace(".", "").replace("-", "")
    cliente = clientes_collection.find_one({"cpf": cpf_clean})
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    
    cliente["_id"] = str(cliente["_id"])
    return cliente

@app.get("/api/cliente/{cpf}/servicos")
async def get_servicos_cliente(cpf: str):
    cpf_clean = cpf.replace(".", "").replace("-", "")
    servicos = list(servicos_collection.find({"cliente_cpf": cpf_clean}))
    
    for servico in servicos:
        servico["_id"] = str(servico["_id"])
        
        # Calculate remaining insurance days
        if servico.get("tem_seguro") and servico.get("data_fim_seguro"):
            try:
                fim_seguro = datetime.strptime(servico["data_fim_seguro"], "%Y-%m-%d")
                hoje = datetime.now()
                dias_restantes = (fim_seguro - hoje).days
                servico["dias_seguro_restantes"] = max(0, dias_restantes)
            except:
                servico["dias_seguro_restantes"] = 0
    
    return servicos

@app.get("/api/promocoes")
async def get_promocoes():
    promocoes = list(promocoes_collection.find({"ativa": True}))
    for promocao in promocoes:
        promocao["_id"] = str(promocao["_id"])
    return promocoes

# Admin endpoints
@app.post("/api/admin/cliente")
async def create_cliente(cliente: Cliente):
    cliente_dict = cliente.dict()
    cliente_dict["id"] = str(uuid.uuid4())
    cliente_dict["cpf"] = cliente_dict["cpf"].replace(".", "").replace("-", "")
    
    # Check if CPF already exists
    existing = clientes_collection.find_one({"cpf": cliente_dict["cpf"]})
    if existing:
        raise HTTPException(status_code=400, detail="Cliente com este CPF já existe")
    
    result = clientes_collection.insert_one(cliente_dict)
    cliente_dict["_id"] = str(result.inserted_id)
    return cliente_dict

@app.post("/api/admin/servico")
async def create_servico(servico: Servico):
    servico_dict = servico.dict()
    servico_dict["id"] = str(uuid.uuid4())
    servico_dict["cliente_cpf"] = servico_dict["cliente_cpf"].replace(".", "").replace("-", "")
    
    # Check if client exists
    cliente = clientes_collection.find_one({"cpf": servico_dict["cliente_cpf"]})
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    
    # Calculate insurance end date automatically (6 months after service date)
    if servico_dict["tem_seguro"]:
        try:
            data_servico = datetime.strptime(servico_dict["data_servico"], "%Y-%m-%d")
            # Add 6 months (approximately 180 days)
            data_fim_seguro = data_servico + timedelta(days=180)
            servico_dict["data_fim_seguro"] = data_fim_seguro.strftime("%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Data de serviço inválida")
    else:
        servico_dict["data_fim_seguro"] = None
    
    result = servicos_collection.insert_one(servico_dict)
    servico_dict["_id"] = str(result.inserted_id)
    return servico_dict

@app.post("/api/admin/promocao")
async def create_promocao(promocao: Promocao):
    promocao_dict = promocao.dict()
    promocao_dict["id"] = str(uuid.uuid4())
    
    result = promocoes_collection.insert_one(promocao_dict)
    promocao_dict["_id"] = str(result.inserted_id)
    return promocao_dict

@app.get("/api/admin/clientes")
async def get_all_clientes():
    clientes = list(clientes_collection.find({}))
    for cliente in clientes:
        cliente["_id"] = str(cliente["_id"])
    return clientes

@app.get("/api/admin/servicos")
async def get_all_servicos():
    servicos = list(servicos_collection.find({}))
    for servico in servicos:
        servico["_id"] = str(servico["_id"])
    return servicos

@app.delete("/api/admin/promocao/{promocao_id}")
async def delete_promocao(promocao_id: str):
    result = promocoes_collection.delete_one({"id": promocao_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Promoção não encontrada")
    return {"success": True}

# Health check
@app.get("/api/health")
async def health_check():
    return {"status": "healthy", "message": "Snap Cell Store API is running"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)