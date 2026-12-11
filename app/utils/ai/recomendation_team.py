from app.configs import settings
import requests
import psycopg
from app.utils.langchain_embed import embeddings
from app.utils.ai.model_balancer import ModelBalancer


class RecomendationTeam:
    @staticmethod
    async def query_rag(question: str, top_k: int = 3):
        question_embedding = embeddings.embed_query(question)

        conn = psycopg.connect(settings.database_url)

        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT content
                    FROM recomendation_team
                    WHERE deleted_at IS NULL
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s;
                    """,
                    (question_embedding, top_k),
                )

                rows = cursor.fetchall()

        finally:
            conn.close()

        context = "\n\n".join(row[0] for row in rows)

        return context

    @staticmethod
    async def recomendation_team(question: str):
        context = await RecomendationTeam.query_rag(question)

        prompt = f"""
Kamu adalah asisten rekomendasi team.

Konteks berisi daftar team yang sedang mencari anggota, dengan format:
"team dengan team_id : <team_id> membutuhkan seseorang dengan skill : <skill yang dibutuhkan team>, dengan deskripsi : <deskripsi kebutuhan team>"

Data user berisi skill dan background yang dimiliki USER.

Tugasmu: rekomendasikan team yang KEBUTUHAN-nya (skill yang diminta team dan deskripsinya) paling sesuai dengan skill dan background user.

Aturan output:
- Kembalikan HANYA array Python, contoh: [{{'team_id': '01M5Y32MGGJYQ56XP29D7QRW7N'}}]
- Key hanya team_id, value string tanpa spasi di awal atau akhir.
- Boleh lebih dari satu team jika lebih dari satu yang cocok.
- Jika tidak ada team di konteks yang cocok dengan user, kembalikan [].
- Jangan menambahkan penjelasan, markdown, code fence, atau teks lain di luar array.

Konteks:
{context}

Data user:
{question}
"""

        model_id = await ModelBalancer.find_first_healthy_model()

        data = {
            "model": model_id,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            "stream": False,
            "max_tokens": 1024,
            "temperature": 0.2,
        }

        response = requests.post(
            f"https://llm.chutes.ai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.api_key_chutes}",
                "Content-Type": "application/json",
            },
            json=data,
            timeout=120,
        )

        response.raise_for_status()

        result = response.json()

        content = result["choices"][0]["message"]["content"].strip()

        return content
