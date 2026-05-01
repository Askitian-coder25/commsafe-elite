import requests
import os
import base64

# Hubtel SMS credentials — set these in your .env file
HUBTEL_CLIENT_ID = os.getenv('HUBTEL_CLIENT_ID')
HUBTEL_CLIENT_SECRET = os.getenv('HUBTEL_CLIENT_SECRET')
HUBTEL_SENDER_ID = os.getenv('HUBTEL_SENDER_ID', 'CommSafe')  # Your sender name

def send_sms(phone_number, message):
    """
    Send an SMS alert via Hubtel's modern Programmable SMS API.
    Phone number format: 233XXXXXXXXX (Ghana format)
    """
    if not HUBTEL_CLIENT_ID or not HUBTEL_CLIENT_SECRET:
        print("[SMS] Error: Hubtel credentials missing in .env")
        return False

    # Normalize Ghana number format
    phone = phone_number.strip().replace(' ', '').replace('+', '')
    if phone.startswith('0'):
        phone = '233' + phone[1:]
    
    # Hubtel API uses Basic Auth (Base64 encoded ClientID:ClientSecret)
    auth_string = f"{HUBTEL_CLIENT_ID}:{HUBTEL_CLIENT_SECRET}"
    auth_header = base64.b64encode(auth_string.encode()).decode()

    url = "https://api-sms.hubtel.com/v1/messages/send"
    payload = {
        "From": HUBTEL_SENDER_ID,
        "To": phone,
        "Content": message,
        "RegisteredDelivery": True
    }
    
    headers = {
        "Authorization": f"Basic {auth_header}",
        "Content-Type": "application/json"
    }

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=10)
        
        if response.status_code in [200, 201]:
            print(f"[SMS] Sent to {phone}: Success")
            return True
        else:
            print(f"[SMS] Failed to {phone}: Status {response.status_code} - {response.text}")
            return False
    except Exception as e:
        print(f"[SMS] Connection Error: {e}")
        return False


def broadcast_alert(users, incident):
    """
    Send SMS alert to all registered community members.
    """
    message = (
        f"[COMMUNITY ALERT] {incident.category.upper()}\n"
        f"Title: {incident.title}\n"
        f"Location: {incident.location}\n"
        f"Priority: {incident.priority.upper()}\n"
        f"Report #{incident.id} — Stay safe!"
    )
    sent_count = 0
    for user in users:
        if user.phone:
            success = send_sms(user.phone, message)
            if success:
                sent_count += 1
    return sent_count