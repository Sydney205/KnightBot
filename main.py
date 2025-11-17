import os
import logging
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import PlainTextResponse
from dotenv import load_dotenv
import requests
from google import genai
from google.genai import types

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")

WHATSAPP_API_URL = f"https://graph.facebook.com/v18.0/{PHONE_NUMBER_ID}/messages"

client = genai.Client(api_key=GOOGLE_API_KEY)


def run_agent(message: str) -> str:
    """
    AI agent function that processes user messages using Google Gemini.
    
    Args:
        message: The user's text message
        
    Returns:
        The AI model's response text
    """
    try:
        prompt = f"""You are a helpful AI assistant integrated with WhatsApp. 
A user has sent you the following message. Please provide a helpful and concise response.

User message: {message}

Your response:"""
        
        response = client.models.generate_content(
            model='gemini-2.0-flash-exp',
            contents=prompt
        )
        
        return response.text
        
    except Exception as e:
        logger.error(f"Error in AI agent: {str(e)}")
        return "Sorry, I encountered an error while processing your message. Please try again."


def send_whatsapp_message(to: str, message: str) -> bool:
    """
    Send a message back to the user via WhatsApp Cloud API.
    
    Args:
        to: The recipient's phone number
        message: The message text to send
        
    Returns:
        True if successful, False otherwise
    """
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": message}
    }
    
    try:
        response = requests.post(WHATSAPP_API_URL, json=payload, headers=headers)
        response.raise_for_status()
        logger.info(f"Message sent successfully to {to}")
        return True
    except Exception as e:
        logger.error(f"Error sending WhatsApp message: {str(e)}")
        return False


@app.get("/whatsapp")
async def verify_webhook(request: Request):
    """
    Webhook verification endpoint for WhatsApp.
    WhatsApp will call this endpoint to verify the webhook URL.
    """
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    if mode == "subscribe" and token == VERIFY_TOKEN:
        logger.info("Webhook verified successfully")
        return PlainTextResponse(challenge)
    else:
        logger.warning("Webhook verification failed")
        raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/whatsapp")
async def receive_message(request: Request):
    """
    Webhook endpoint for receiving WhatsApp messages.
    Processes incoming messages and sends AI-generated responses.
    """
    try:
        body = await request.json()
        logger.info(f"Received webhook: {body}")
        
        if body.get("object") == "whatsapp_business_account":
            entries = body.get("entry", [])
            
            for entry in entries:
                changes = entry.get("changes", [])
                
                for change in changes:
                    value = change.get("value", {})
                    messages = value.get("messages", [])
                    
                    for message in messages:
                        message_type = message.get("type")
                        
                        if message_type == "text":
                            from_number = message.get("from")
                            message_body = message.get("text", {}).get("body", "")
                            
                            logger.info(f"Message from {from_number}: {message_body}")
                            
                            if "bot" in message_body.lower():
                                logger.info("Trigger word 'bot' detected, processing with AI agent")
                                
                                ai_response = run_agent(message_body)
                                
                                send_whatsapp_message(from_number, ai_response)
                            else:
                                logger.info("Trigger word not found, ignoring message")
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"Error processing webhook: {str(e)}")
        return {"status": "error", "message": str(e)}


@app.get("/")
async def root():
    """
    Root endpoint to verify the server is running.
    """
    return {
        "status": "running",
        "service": "WhatsApp AI Bot",
        "endpoints": {
            "webhook_verify": "GET /whatsapp",
            "webhook_receive": "POST /whatsapp"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
