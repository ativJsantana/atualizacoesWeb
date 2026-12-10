"""Validacao de identidade e da excecao de pre-visualizacao local."""
from __future__ import annotations
import time


def previa_local_permitida(fonte, flag, endereco):
    return fonte=='snapshot' and flag=='1' and endereco in {'127.0.0.1','localhost'}


def usuario_autorizado(claims, permitidos, agora=None):
    agora=time.time() if agora is None else agora
    email=str(claims.get('email','')).strip().casefold()
    if not email or claims.get('email_verified') is not True:
        return False
    if claims.get('iss') not in {'accounts.google.com','https://accounts.google.com'}:
        return False
    try:
        if float(claims['exp']) <= agora:
            return False
    except (ValueError,KeyError,TypeError):
        return False
    return email in {str(e).strip().casefold() for e in permitidos}
