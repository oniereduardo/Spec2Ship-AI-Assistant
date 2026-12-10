# Salida de red por conexión de GitLab/GitHub

Cada conexión de GitLab o GitHub (la principal y las adicionales) puede salir hacia su servidor por una ruta propia:

| Ruta | Qué hace |
|---|---|
| **Sistema** (por defecto) | Usa la red y el proxy del sistema, como siempre. Es lo que tienen todas las conexiones existentes. |
| **Red concreta** | Cada conexión TCP hacia el servidor sale atada a una red del equipo: Wi-Fi, Ethernet o VPN. |
| **Proxy** | Va por un proxy HTTP con `CONNECT`, sin autenticación, con Basic, con Digest (MD5 y SHA-256) o con NTLM (NTLMv2). Opcionalmente, «llegar al proxy por la red…» ata la conexión hacia el proxy a una red concreta. |

La ruta se aplica a todo el tráfico de esa conexión:
- la prueba de conexión;
- las consultas de merge requests, pull requests, pipelines, issues y publicación;
- el `git fetch` HTTPS y SSH de los repositorios cuyo remoto apunta a su servidor.

Dos conexiones pueden usar rutas distintas a la vez, aunque apunten al mismo servidor. No se tocan ni las rutas del sistema, ni las variables globales, ni la configuración de Git del usuario.

## Dónde se configura

En **Ajustes › Integraciones**, en la tarjeta de cada conexión, la sección **Salida de red**. También aparece al crear una conexión nueva.

- **Probar ruta** guarda la conexión y abre una conexión con su servidor por esa ruta. Muestra:
  - la red y la IP local usadas;
  - la latencia;
  - si el proxy aceptó la autenticación;
  - el resultado de la llamada a la API, si hay token.
- La contraseña del proxy se guarda en el llavero del sistema (`conn_<id>_proxy_password`). La API nunca la devuelve. Si el campo se deja vacío, se conserva la guardada.
- Si hay una VPN activa y la ruta sale por otra red, el panel avisa: puede ir contra la política de tu empresa, y algunos clientes VPN bloquean el tráfico fuera del túnel.

## Falla cerrada

Si la ruta elegida no está disponible, la operación falla con un mensaje que nombra la conexión y la ruta, y nunca se intenta otra salida. Puede ser:
- una red ausente (VPN desconectada), desactivada o sin IP;
- un proxy que no responde, que rechaza el usuario o que no abre el túnel.

> Conexión «GitLab del banco», salida por el proxy proxy.banco:8080: el proxy rechaza el usuario o la contraseña

## Seguridad, VPN y DNS

- **Basic envía la contraseña al proxy sin cifrar**, solo codificada en Base64, en cada conexión. Úsalo solo si el tramo hasta el proxy es de confianza (la red de la oficina, o la VPN). **Digest** no envía la contraseña: responde al reto del proxy con un resumen MD5 o SHA-256, y si el proxy ofrece SHA-256 se prefiere.
- **NTLM** (proxies de empresa con Active Directory) tampoco envía la contraseña: responde al desafío del proxy con NTLMv2, nunca con NTLMv1 ni LM. Escribe el usuario como `DOMINIO\usuario` o `usuario@dominio`. Los tres pasos de NTLM van por la misma conexión con el proxy. Si el desafío trae la hora, la respuesta lleva además el MIC, la firma que impide alterar los mensajes. Kerberos (`Negotiate`) y usar la sesión de Windows sin escribir la contraseña no están soportados: si el proxy solo ofrece `Negotiate`, el error lo dice.
- **Política de la VPN.** Elegir una red distinta de la VPN activa saca ese tráfico del túnel, lo que puede ir contra la política de tu empresa. Además, algunos clientes VPN (con «bloquear el tráfico fuera del túnel») lo impiden, y entonces la ruta falla.
- **DNS.**
  - Con **Red concreta**, el nombre del servidor lo resuelve el sistema, igual que hoy. Si el servidor solo existe en el DNS de la VPN y la VPN está desconectada, el error es «no se pudo resolver el servidor».
  - Con **Proxy**, el nombre lo resuelve el proxy: el backend envía `CONNECT servidor:443`.
- La contraseña del proxy, la cabecera `Proxy-Authorization` y los tokens de la pasarela no aparecen en la API, los eventos, los mensajes de error, las exportaciones ni los registros.

## Diagnóstico

1. En la tarjeta de la conexión, pulsa **Probar ruta**.
2. Lee el resultado:
   - **Red e IP local:** confirma que la conexión salió por la interfaz que elegiste. Si la IP no es la esperada, revisa qué red está seleccionada y pulsa «Actualizar redes».
   - **«esa red no está en este equipo»:** la VPN está desconectada o el adaptador cambió de nombre. Conéctala o elige la red otra vez.
   - **«el proxy pide usuario y contraseña» o «rechaza el usuario o la contraseña»:** activa «Requiere autenticación» o revisa las credenciales. El problema no es el token de GitLab o GitHub.
   - **«el proxy pide otro método de autenticación (ofrece: …)»:** elige uno de los que ofrece: Basic, Digest o NTLM. Si solo ofrece `Negotiate` (Kerberos), pide a tu equipo de sistemas que el proxy admita también NTLM o Basic.
   - **«el proxy cortó la conexión durante la autenticación NTLM»:** el proxy cerró la conexión entre el desafío y la respuesta. Suele ser un balanceador entre el equipo y el proxy que no mantiene la conexión.
   - **Ruta correcta pero falla la API:** la ruta funciona y el problema está después. El mensaje dice qué pasó:
     - el servidor no completó el saludo TLS o no respondió a tiempo: es la red de destino, la VPN o un cortafuegos;
     - el certificado no se acepta: puede ser un proxy que inspecciona HTTPS (ver [Certificados](#certificados-y-proxies-que-inspeccionan-https));
     - el token no es válido o no tiene permisos (ver [Permisos del token](#permisos-del-token)).
3. En un `git fetch` que falla, el mensaje indica qué remoto, qué conexión y qué ruta fallaron.

## Certificados y proxies que inspeccionan HTTPS

Algunos proxies de empresa abren el HTTPS para inspeccionarlo y presentan su propio certificado en lugar del del servidor. El navegador lo acepta porque el certificado raíz del proxy está instalado en el equipo.

- **Spec2Ship usa los certificados del sistema**: el llavero de macOS, el almacén de Windows y los de OpenSSL en Linux. Si el raíz del proxy está instalado en el equipo, no hay que hacer nada más.
- **Si no lo está**, «Probar ruta» falla en la fase TLS y muestra el certificado que presenta el servidor: a quién se emitió, quién lo emitió, su validez y su huella SHA-256. Se propone el más alto de la cadena, normalmente el raíz del proxy, que vale para todos los servidores que inspecciona.
  - **Confiar en este certificado** lo guarda para esa conexión. Solo se guarda si el servidor sigue presentando la huella que viste. Si con él tampoco se acepta el servidor (por ejemplo, el certificado es para otro nombre), no se guarda y se explica por qué.
  - **Importar certificado raíz (.pem/.cer)** hace lo mismo con el archivo que te dé tu equipo de sistemas, en PEM o DER.
  - **Dejar de confiar** lo retira, y la siguiente prueba vuelve a fallar.
- Confía en un certificado solo si es el del proxy o el servidor de tu empresa: quien lo controle podría leer tu token. Compara la huella con la que te dé tu equipo de sistemas.
- **La verificación nunca se desactiva.** Se siguen comprobando el certificado y el nombre del servidor. No hay ninguna opción para saltárselos.
- El certificado de confianza es **de una sola conexión**: las demás no lo usan. Vale para la API, las consultas de MR/PR y pipelines y el `git fetch` HTTPS, con cualquier ruta, también «Sistema».
- Si el servidor presenta luego otro certificado, vuelve a fallar con el nuevo a la vista. Nunca se acepta solo.
- Confiar, importar y dejar de confiar solo se puede desde un **navegador emparejado** con el panel. Un agente, que tiene el token de la API pero no la sesión del panel, no puede hacerlo.
- Se guarda en `config.json` › `git_tls` (el certificado y su huella, que no son secretos). Al borrar la conexión se borra también.
- **git**: con un certificado de confianza, el `git fetch` HTTPS de esa conexión usa `http.sslCAInfo` con un archivo que reúne los certificados raíz del sistema y el de confianza (en `~/.ai-orchestrator/tls/`). En Windows se añade `http.sslBackend=openssl`, porque el backend por defecto de Git para Windows (schannel) ignora `sslCAInfo`.

## Permisos del token

Spec2Ship solo lee con el token: merge/pull requests, pipelines y el usuario de la conexión. El `git fetch` usa tus credenciales de git, no este token.

| Proveedor | Permiso | Sin él |
|---|---|---|
| GitLab | `read_api` (o `api`) | No se leen merge requests ni pipelines. |
| GitHub, token clásico | `repo` | Solo se ven repositorios públicos. |
| GitHub, token detallado | Lectura de *Pull requests*, *Actions* y *Metadata* del repositorio | La llamada devuelve 403. |

- **Al probar la conexión** se comprueban los permisos del token aunque la prueba pase: en GitLab con `GET /api/v4/personal_access_tokens/self`, y en GitHub con la cabecera `X-OAuth-Scopes`. Si falta uno, el panel lo avisa antes de que falle una consulta. Un token detallado de GitHub no dice sus permisos, así que solo se avisa cuando una llamada falla.
- **Si una llamada devuelve 403**, el error dice qué permiso falta. GitLab lo indica con `insufficient_scope`, en el cuerpo o en `WWW-Authenticate`. GitHub lo indica con `X-Accepted-OAuth-Scopes`, o con `X-Accepted-GitHub-Permissions` en los tokens detallados.
- El aviso trae el enlace **Crear token con los permisos correctos**, que abre la página del proveedor con el nombre y el permiso ya marcados:
  - GitLab 17 o posterior: `/-/user_settings/personal_access_tokens`;
  - GitLab anterior: `/-/profile/personal_access_tokens`.
  - GitHub y GitHub Enterprise: `/settings/tokens/new`.

## Cómo funciona

```mermaid
flowchart LR
    subgraph Backend
        API[API GitLab/GitHub<br/>egress.open_url] -->|Proxy-Authorization<br/>token de la conexión| GW
        GIT[git fetch &lt;remoto&gt;<br/>egress.git_env] -->|https_proxy en su entorno| GW
        SSH[git fetch SSH<br/>ProxyCommand egress_ssh_proxy.py] -->|CONNECT host:22| GW
        GW[Pasarela local<br/>127.0.0.1:puerto aleatorio]
    end
    GW -->|Sistema| NET((Servidor))
    GW -->|Red concreta: socket atado a la interfaz| NET
    GW -->|Proxy: CONNECT + Basic/Digest/NTLM| PX[Proxy de la empresa] --> NET
```

- **Pasarela local** (`egress_gateway.py`):
  - Escucha solo en `127.0.0.1`, en un puerto aleatorio.
  - Arranca la primera vez que una conexión usa una ruta distinta de «Sistema» y se cierra al apagar el backend.
  - Cada conexión tiene un token que cambia en cada arranque y se compara en tiempo constante. Una petición sin token válido recibe un 407 y no sale a la red.
- **Atado a la red**, sin privilegios de administrador:
  - macOS: `IP_BOUND_IF`/`IPV6_BOUND_IF`;
  - Linux: `SO_BINDTODEVICE`, o la IP de origen con la comprobación de `ip route get`;
  - Windows: la IP de origen de la interfaz.

  La IP se resuelve en cada conexión, así que un cambio por DHCP no rompe la ruta.
- **git**: sin rutas configuradas, `git fetch --all --prune`, como siempre. Si algún remoto tiene ruta, cada remoto se descarga por separado (`git fetch --prune <remoto>`) con la de su conexión.
  - El token va en el entorno de ese proceso (`https_proxy` y `GIT_CONFIG_PARAMETERS`), nunca en `argv`.
  - Los remotos SSH usan `GIT_SSH_COMMAND` con `-o ProxyCommand=…`, respetando el `core.sshCommand` o el `GIT_SSH_COMMAND` del usuario.
  - Con un cliente que no es OpenSSH (plink, o `GIT_SSH` a secas), la ruta falla con un mensaje que lo explica.

## API

| Método | Ruta | Uso |
|---|---|---|
| `GET` | `/api/integrations/network/interfaces` | Redes del equipo: `id`, `label`, `kind` (wifi, ethernet, vpn u other), `up`, `ipv4` e `ipv6`. |
| `PUT` | `/api/integrations/{id}` | `egress` (`{mode:"system"}`, `{mode:"interface", interface}` o `{mode:"proxy", proxy:{host, port, auth, user, via_interface}}`) y `proxy_password`. |
| `POST` | `/api/integrations` | Lo mismo al crear la conexión. |
| `POST` | `/api/integrations/{id}/egress/test` | Prueba la ruta guardada: `ok`, `stage` (route, tls o api), `interface`, `local_ip`, `latency_ms`, `proxy_auth`, `tls`, `api` y `error`. `tls` trae `status` (ok, untrusted o error), `trusted` y, si no se acepta, `chain` y `proposed` (sujeto, emisor, validez y `sha256`). `api.token` trae el permiso que falta (`missing`) y `create_url`. |
| `POST` | `/api/integrations/{id}/tls/trust` | `{sha256}`: confía en el certificado del servidor con esa huella. 409 si el servidor presenta ahora otro y 400 si con él tampoco se acepta. Solo desde un navegador emparejado. |
| `POST` | `/api/integrations/{id}/tls/import` | `{data}`: certificado en PEM, o DER en base64. Solo desde un navegador emparejado. |
| `DELETE` | `/api/integrations/{id}/tls/trust` | Deja de confiar en el certificado. Solo desde un navegador emparejado. |

Una ruta no válida devuelve **422** con un error por campo (`detail: [{field, loc, msg}]`) y no cambia nada. Puede ser:
- un host con esquema, ruta o usuario;
- un puerto fuera de 1-65535;
- autenticación sin usuario o sin contraseña;
- una red que no está en el equipo.

Una red que ya estaba guardada se acepta aunque falte ahora, para poder editar el resto de la conexión con la VPN desconectada.
