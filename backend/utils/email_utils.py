import smtplib
from email.message import EmailMessage
from config import get_settings
from config import get_settings

settings = get_settings()

def send_reset_password_email(to_email: str, reset_token: str):
    if not settings.smtp_username or not settings.smtp_password:
        print("🔴 SMTP credentials are not configured in .env")
        print(f"👉 RESET LINK: {settings.frontend_url}/reset-password?token={reset_token}")
        return False
        
    reset_link = f"{settings.frontend_url}/reset-password?token={reset_token}"
    
    msg = EmailMessage()
    msg['Subject'] = "CineLog - Şifre Sıfırlama Talebi 🔐"
    msg['From'] = f"CineLog <{settings.smtp_username}>"
    msg['To'] = to_email
    
    # HTML E-posta Şablonu
    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Şifre Sıfırlama</title>
    </head>
    <body style="margin: 0; padding: 0; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #0a0118; color: #ffffff;">
        <table width="100%" border="0" cellspacing="0" cellpadding="0" style="background-color: #0a0118; padding: 40px 0;">
            <tr>
                <td align="center">
                    <table width="600" border="0" cellspacing="0" cellpadding="0" style="background-color: #111111; border-radius: 16px; border: 1px solid rgba(168, 85, 247, 0.2); overflow: hidden;">
                        <!-- Header / Logo Area -->
                        <tr>
                            <td align="center" style="padding: 40px 0 20px 0; background: linear-gradient(135deg, rgba(168, 85, 247, 0.1) 0%, rgba(236, 72, 153, 0.1) 100%);">
                                <div style="width: 80px; height: 80px; background: linear-gradient(135deg, #a855f7 0%, #ec4899 100%); border-radius: 20px; text-align: center; line-height: 80px; font-weight: 900; font-size: 32px; color: white; margin: 0 auto; transform: rotate(45deg);">
                                    <div style="transform: rotate(-45deg);">CL</div>
                                </div>
                                <h1 style="color: #ffffff; margin-top: 30px; font-size: 28px; letter-spacing: 2px;">CineLog</h1>
                            </td>
                        </tr>
                        
                        <!-- Content Area -->
                        <tr>
                            <td style="padding: 40px;">
                                <h2 style="color: #a855f7; margin-top: 0; font-size: 22px;">Merhaba, Sinemasever! 👋</h2>
                                <p style="color: #cbd5e1; font-size: 16px; line-height: 1.6;">
                                    CineLog hesabınız için bir şifre sıfırlama talebinde bulundunuz. Yeni bir şifre belirlemek için aşağıdaki butona tıklamanız yeterli.
                                </p>
                                
                                <div style="text-align: center; margin: 40px 0;">
                                    <a href="{reset_link}" style="display: inline-block; background: linear-gradient(to right, #a855f7, #ec4899); color: #ffffff; text-decoration: none; font-weight: bold; font-size: 16px; padding: 16px 32px; border-radius: 8px; text-transform: uppercase; letter-spacing: 1px; box-shadow: 0 4px 15px rgba(168, 85, 247, 0.4);">
                                        ŞİFREYİ YENİLE
                                    </a>
                                </div>
                                
                                <p style="color: #94a3b8; font-size: 14px; line-height: 1.5; margin-bottom: 0;">
                                    ⚠️ Bu bağlantının geçerlilik süresi <strong>15 dakikadır.</strong><br>
                                    Eğer bu talebi siz yapmadıysanız, hesabınız güvendedir ve bu e-postayı dikkate almayabilirsiniz.
                                </p>
                            </td>
                        </tr>
                        
                        <!-- Footer -->
                        <tr>
                            <td align="center" style="padding: 24px; background-color: #05000c; border-top: 1px solid rgba(255,255,255,0.05);">
                                <p style="color: #64748b; font-size: 12px; margin: 0;">
                                    İyi Seyirler,<br>
                                    <strong>CineLog Ekibi</strong> 🍿
                                </p>
                            </td>
                        </tr>
                    </table>
                    
                    <p style="color: #475569; font-size: 12px; margin-top: 20px;">
                        © 2026 CineLog. Tüm hakları saklıdır.
                    </p>
                </td>
            </tr>
        </table>
    </body>
    </html>
    """
    
    msg.set_content(html_body, subtype='html')
    
    try:
        server = smtplib.SMTP(settings.smtp_server, settings.smtp_port)
        server.starttls()
        server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f"🔴 Error sending email: {e}")
        return False
