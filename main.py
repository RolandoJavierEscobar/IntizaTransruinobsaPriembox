import os
import sys
from dotenv import load_dotenv
from hdbcli import dbapi
from ftplib import FTP_TLS, error_perm
from datetime import datetime
from pathlib import Path


def conectar_y_subir(HANA_CONFIG, FTP_CONFIG, sp_name, cabecera, local_filename, prefix_ftp, ruta_ftp):
    connection = None
    cursor = None  # <--- 1. INICIALIZA AQUÍ PARA EVITAR EL "UNBOUND"
    try:
        print(f"\n--- Iniciando Proceso para {prefix_ftp} ---")
        
        # Conexión a SAP HANA
        connection = dbapi.connect(**HANA_CONFIG)
        print("Conexión exitosa a SAP HANA.")
        
        cursor = connection.cursor()
        cursor.callproc(f"{HANA_CONFIG['database']}.{sp_name}", ())
        rows = cursor.fetchall()

        # Generación del archivo local
        with open(local_filename, "w", encoding="utf-8") as file:
            file.write(cabecera.replace("|", "\t") + "\n")
            for row in rows:
                file.write(row[0].replace("|", "\t") + "\n")
        
        print(f"Datos recuperados y guardados en {local_filename}")

        # Proceso FTP
        try:
            ftps = FTP_TLS(FTP_CONFIG["host"])
            ftps.login(user=FTP_CONFIG["user"], passwd=FTP_CONFIG["pass"])
            ftps.prot_p()
            
            print(f"Conectado a FTP. Cambiando a: {ruta_ftp}")
            ftps.cwd(ruta_ftp)
            
            fecha_str = datetime.now().strftime("%d%m%Y%H%M%S")
            name_file_final = f"{prefix_ftp}_{fecha_str}.txt"
            
            try:
                with open(local_filename, "rb") as f:
                    ftps.storbinary(f"STOR {name_file_final}", f)
                    print(f"Archivo subido exitosamente: {name_file_final}")
            except error_perm:
                print ("No tienes los permisos suficientes.")
            # Cierra la conexión
            ftps.close()

        except Exception as e:
            print(f"Error en FTP: {e}")

    except Exception as e:
        print(f"Error General: {e}")
    finally:
        if connection and connection.isconnected():
            # 2. VALIDACIÓN DE SEGURIDAD EN EL FINALLY
            if cursor is not None:
                cursor.close()
                print("Cursor cerrado.")

            if connection is not None and connection.isconnected():
                connection.close()
                print("Conexión HANA cerrada.")

            archivo = Path(local_filename)
            if archivo.exists():
                archivo.unlink()
                print(f"Archivo temporal {local_filename} eliminado.")

def obtener_ruta_env():
    """
    Permite encontrar el .env tanto si corre en desarrollo 
    como si es ejecutado dentro del .exe compilado con PyInstaller.
    """
    if getattr(sys, 'frozen', False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, '.env')

def ejecutar_sp_hana():
    # 1. Cargar .env
    env_path = obtener_ruta_env()
    if not os.path.exists(env_path):
        print(f"❌ Error: No se encontró el archivo .env en: {env_path}")
        input("\nPresiona Enter para salir...")
        sys.exit(1)

    load_dotenv(dotenv_path=env_path)

    # 2. Credenciales comunes
    HANA_CONFIG_BASE = {
    "address": os.getenv("HANA_HOST"),
    "port": int(os.getenv("HANA_PORT", "30015")),
    "user": os.getenv("HANA_USER"),
    "password": os.getenv("HANA_PASS")
    }

    FTP_CONFIG = {
    "host": os.getenv("FTP_HOST"),
    "port": int(os.getenv("FTP_PORT","21")),
    "user": os.getenv("FTP_USER"),
    "pass": os.getenv("FTP_PASS")
    }

    # 3. Lista de esquemas/Bases de datos a procesar desde tu .env
    empresas = [
        {"nombre": "INTIZA", "schema": os.getenv("HANA_DB_INTIZA")},
        {"nombre": "TRANSRUINOBSA", "schema": os.getenv("HANA_DB_TRANSRUINOBSA")},
        {"nombre": "PRIMEBOX", "schema": os.getenv("HANA_DB_PRIMEBOX")},
    ]

    print("==================================================")
    print(" INICIANDO PROCESO EN SAP HANA PARA MÚLTIPLES BDD ")
    print("==================================================\n")

    for emp in empresas:
        nombre_empresa = emp["nombre"]
        schema = emp["schema"]
        RUTA_CUSTOMER = "RUTA_CUSTOMER_" + nombre_empresa
        RUTA_UPDATES="RUTA_UPDATES_" + nombre_empresa
        RUTA_PENDINGS="RUTA_PENDINGS_" + nombre_empresa

        if not schema:
            print(f"⚠️ Omite {nombre_empresa}: Esquema no configurado en el .env")
            continue
        # Creamos una copia de la configuración base y agregamos la base de datos/esquema
        config_conexion = HANA_CONFIG_BASE.copy()
        config_conexion["database"] = emp["schema"]
        
        print(f"🔄 Conectando a {nombre_empresa} [Esquema: {schema}]...")

        try:
            # --- EJECUCIÓN DE LOS 3 PROCESOS ---

            # 1. CUSTOMERS
            conectar_y_subir(
                config_conexion,
                FTP_CONFIG,
                sp_name="SYP_SP_CONSULTA_DATA_CUSTOMER",
                cabecera="Codigo SN|Nombre SN|Correo cliente|Telefono 1|NOMBRE PERSONA CONTACTO|Clase de Sujeto|Destinatario de factura: Calle|Destinatario de factura: Estado|Destinatario de factura: Ciudad|Cuentas de deudor/acreedor|Destinatario de factura: Condado|Codigo de condiciones de pago|Codigo de grupo|Numero de identificacion fiscal|correo operativo CAI|Jefe de operaciones|CORREO JEFE|GESTOR|EMITE RETENCION",
                local_filename="resultados_Customer.txt",
                prefix_ftp="Customer",
                ruta_ftp=os.getenv(RUTA_CUSTOMER)
            )

            # 2. UPDATES
            conectar_y_subir(
                config_conexion,
                FTP_CONFIG,
                sp_name="SYP_SP_CONSULTA_DATA_UPDATES",
                cabecera="Doc|Fecha|CardCode|Cliente|Tipo de Fact|Base00|Base12|Descuento|Total|IVA|TotDoc|Saldo|Retencion|Ret|sapRet",
                local_filename="resultados_updates.txt",
                prefix_ftp="Updates",
                ruta_ftp=os.getenv(RUTA_UPDATES)
            )

            # 3. PENDINGS
            conectar_y_subir(
                config_conexion,
                FTP_CONFIG,
                sp_name="SYP_SP_CONSULTA_DATA_PENDINGS",
                cabecera="Codigo|Nombre SN|Asiento|Doc Interno|Tramite|Origen|Fecha Sap|Saldo|Comentarios|Cuenta",
                local_filename="resultados_pendings.txt",
                prefix_ftp="Pendings",
                ruta_ftp=os.getenv(RUTA_PENDINGS)
            )

        except dbapi.Error as err:
            print(f"❌ Error de SAP HANA en {nombre_empresa}: {err}\n")
        except Exception as e:
            print(f"❌ Error inesperado en {nombre_empresa}: {e}\n")

if __name__ == "__main__":
    ejecutar_sp_hana()
    print("==================================================")
    print("Proceso finalizado.")
    # input("Presiona Enter para cerrar...")