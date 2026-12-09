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
     - el certificado no se acepta: puede ser un proxy que inspecciona HTTPS;
     - el token no es válido o no tiene permisos.
3. En un `git fetch` que falla, el mensaje indica qué remoto, qué conexión y qué ruta fallaron.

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
| `POST` | `/api/integrations/{id}/egress/test` | Prueba la ruta guardada: `ok`, `stage` (route o api), `interface`, `local_ip`, `latency_ms`, `proxy_auth`, `api` y `error`. |

Una ruta no válida devuelve **422** con un error por campo (`detail: [{field, loc, msg}]`) y no cambia nada. Puede ser:
- un host con esquema, ruta o usuario;
- un puerto fuera de 1-65535;
- autenticación sin usuario o sin contraseña;
- una red que no está en el equipo.

Una red que ya estaba guardada se acepta aunque falte ahora, para poder editar el resto de la conexión con la VPN desconectada.
