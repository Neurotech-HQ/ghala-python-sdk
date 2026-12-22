"""GHALA_KEY=ghala_test_... python examples/otp.py"""

from ghala import Ghala

ghala = Ghala()

sent = ghala.otp.send(identifier="255712345678", channels=["whatsapp", "sms"], purpose="login")

# Later, when the person types the code:
checked = ghala.otp.verify(otp_id=sent.otp_id, code="482913")
print(checked.verified)
