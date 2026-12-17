import os
import struct

from azure.identity import DefaultAzureCredential
from sqlalchemy import create_engine, event

from support.support import SingletonMeta


class AzureSQLManager(metaclass=SingletonMeta):
    SQL_COPT_SS_ACCESS_TOKEN = 1256
    TOKEN_SCOPE = "https://database.windows.net/.default"

    def __init__(self):
        connection_string = os.getenv("SQL_CONNSTRING")
        if not connection_string:
            raise RuntimeError("SQL_CONNSTRING is required for Parcels Manager.")

        self.credential = DefaultAzureCredential()
        self.engine = create_engine(connection_string, pool_pre_ping=True)
        event.listen(self.engine, "do_connect", self._provide_access_token)

    def _provide_access_token(self, dialect, connection_record, connection_args, kwargs):
        connection_args[0] = connection_args[0].replace(
            ";Trusted_Connection=Yes",
            "",
        )
        token = self.credential.get_token(self.TOKEN_SCOPE).token
        token_bytes = token.encode("utf-16-le")
        token_struct = struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)
        kwargs["attrs_before"] = {self.SQL_COPT_SS_ACCESS_TOKEN: token_struct}
