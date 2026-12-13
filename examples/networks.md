# Computer Networks

Notes for the CN mid term. Cards are made from the Q/A pairs, the `::` lines and the cloze sentences.

## OSI model

Q: How many layers does the OSI model have?
A: Seven: physical, data link, network, transport, session, presentation, application.

Q: Which layer is responsible for routing?
A: The network layer (layer 3).

The {{c1::transport}} layer provides end-to-end delivery, and TCP adds {{c2::reliability::what TCP guarantees}} on top of IP.

## Transport layer

TCP :: Connection oriented, reliable, ordered byte stream with flow and congestion control
UDP :: Connectionless, no delivery guarantee, low overhead #exam
Port 443 ::: HTTPS

### Handshake

Q: What are the three steps of the TCP handshake?
A: SYN, SYN-ACK, ACK.
![three way handshake](img/handshake.svg)

## Application layer

## What does DNS do?
It turns a domain name like example.com into an IP address. It mostly uses UDP port 53.

## Duplicates on purpose
TCP :: same front as above, will be skipped

```
code blocks are ignored :: so this is not a card
```
