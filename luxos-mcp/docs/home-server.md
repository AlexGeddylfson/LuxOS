# A home server for LuxOS

Most people need no server: each LuxOS computer has its own Crane and its own AI model. A home server is
for a house with several people or several computers that want **one Crane and one Poly for everybody**,
each person with their own chats and files, and the phones too.

```
 LuxOS computers, phones ──► home server: Crane Gate (Crane + Poly for each person)
                                   │
                                   ├── asks for answers ──► the AI model on a LuxOS computer (port 1234)
                                   └── asks for pictures ─► that computer's Studio (port 7391)
```

The server can be small (no graphics card): the model and the pictures stay on a LuxOS computer with
the card.

## 1. On the LuxOS computer with the graphics card

Share its model with the house, and turn on its Studio (pictures, videos and songs):

```bash
luxos-extras share on        # the model, on port 1234, for this network only
luxos-mcp studio on          # prints the Studio's address and key: keep them for step 3
```

Both answer only on the home network. `luxos-mcp studio new-key` makes a new key if one gets out.

## 2. On the server: Crane Gate

Crane Gate gives every person their own Crane and Poly behind one sign-in. Install it as its own
guide says: <https://git.obsrh.life/stephen/Gate#install> (Ubuntu 22.04 or newer, Python 3.10).

Then, on its Account page, add the model server: the LuxOS computer's address, such as
`http://192.168.1.100:1234/v1`, and choose its model as the main model. Add the people.

## 3. On the server: the studio tools

So each person's Crane can make pictures, game art, videos and songs on the LuxOS computer:

```bash
sudo apt install ./luxos-studio-server_*_all.deb      # from LuxOS's feed
sudo luxos-studio-server connect http://192.168.1.100:7391 THE-KEY
sudo luxos-studio-server                              # each account, and whether it has the tools
```

That gives the tools to every account there. Give numbers for some only (`... THE-KEY 1 3`), and run it
again after adding people. `sudo luxos-studio-server disconnect` takes them away. What is made is kept in
each person's projects, in `made`.

A Crane of your own instead of Gate works too, if it listens on a socket (`uvicorn ... --uds PATH`): give
`--socket PATH --data DIR --workspace DIR` (its socket, `CRANE_DATA_DIR` and `CRANE_WORKSPACE`).

## 4. On each LuxOS computer and phone

- **Crane**: in the Crane app's settings, the server's address, such as `http://192.168.1.100:8888`, and
  sign in. The bar, the corner and `ask` follow. If it says it is offline, the status strip says why.
- **Poly**: the Poly app's sign-in: `http://192.168.1.100:8899`.
- **Phones**: the Poly app, the same address.

## When something is wrong

- **Crane says "No server"**: the server is off, or the address is wrong.
- **Crane says "Signed out"**: open the Crane app and sign in again.
- **Pictures fail**: on the LuxOS computer, `luxos-mcp studio status`; on the server,
  `luxos-studio-server` says whether each account is connected.
- **No answers at all**: on the LuxOS computer, `luxos-model` says whether the model runs and is shared.
