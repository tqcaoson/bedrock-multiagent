"""AgentCore Runtime entrypoint.

Deploys the exact same Strands 3-agent flow as the local CLI to Amazon
Bedrock AgentCore Runtime, so it can be invoked and tested from the AWS
Console (Agents page) as well as via API.
"""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from src.service import answer_question

app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload: dict) -> dict:
    question = (payload.get("prompt") or payload.get("question") or "").strip()
    if not question:
        return {"result": "Hãy gửi câu hỏi trong trường 'prompt'."}
    lang = payload.get("lang", "vi")
    return {"result": answer_question(question, lang)}


if __name__ == "__main__":
    app.run()
