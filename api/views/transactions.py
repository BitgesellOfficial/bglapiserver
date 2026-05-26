from aiohttp import web
import traceback
import json
from model import tx_by_pointers_opt_tx
from model import tx_hash_by_pointers
from pybgl import s2rh
from utils import APIException
from utils import INTERNAL_SERVER_ERROR
from utils import PARAMETER_ERROR
from utils import JSON_DECODE_ERROR


def _transaction_pointer_to_int(pointer):
    k = pointer.split(":")
    b = int(k[0])
    t = int(k[1])
    if b < 0:
        raise ValueError()
    if t < 0:
        raise ValueError()
    return (b << 39) + (t << 20)


def _parse_transaction_pointer_list(data, limit, allow_hashes=False):
    if not isinstance(data, list):
        raise APIException(JSON_DECODE_ERROR, "invalid transaction pointers list")
    if len(data) > limit:
        raise APIException(PARAMETER_ERROR, "only %s transactions per request limit" % limit)

    pointers = list()
    hashes = list()
    for pointer in data:
        if not isinstance(pointer, str):
            raise APIException(PARAMETER_ERROR, "invalid transaction pointer %s" % pointer)
        if allow_hashes and len(pointer) == 64:
            try:
                hashes.append(s2rh(pointer))
            except:
                raise APIException(PARAMETER_ERROR, "invalid transaction hash %s" % pointer)
        else:
            try:
                pointers.append(_transaction_pointer_to_int(pointer))
            except:
                raise APIException(PARAMETER_ERROR, "invalid transaction pointer %s" % pointer)
    return pointers, hashes


async def get_transaction_by_pointer_list(request):
    log = request.app["log"]
    log.info("POST %s" % str(request.rel_url))
    status = 500
    response = {"error_code": INTERNAL_SERVER_ERROR,
                "message": "internal server error",
                "details": ""}
    option_raw_tx = False
    try:
        if request.rel_url.query['raw_tx'] in ('True','1'):
            option_raw_tx = True
    except:
        pass

    try:
        try:
            await request.post()
            data = await request.json()
        except:
            raise APIException(JSON_DECODE_ERROR, "invalid transaction pointers list")

        pointers, hashes = _parse_transaction_pointer_list(data, 100, allow_hashes=True)
        response = await tx_by_pointers_opt_tx(pointers, hashes, option_raw_tx, request.app)
        status = 200
    except APIException as err:
        status = err.status
        response = {"error_code": err.err_code,
                    "message": err.message,
                    "details": err.details}
    except Exception as err:
        if request.app["debug"]:
            log.error(str(traceback.format_exc()))
        else:
            log.error(str(err))
    finally:
        return web.json_response(response, dumps=json.dumps, status = status)

async def get_transaction_hash_by_pointers(request):
    log = request.app["log"]
    log.info("POST %s" % str(request.rel_url))
    status = 500
    response = {"error_code": INTERNAL_SERVER_ERROR,
                "message": "internal server error",
                "details": ""}
    try:
        try:
            await request.post()
            data = await request.json()
        except Exception:
            raise APIException(JSON_DECODE_ERROR, "invalid transaction pointers list")

        pointers, _ = _parse_transaction_pointer_list(data, 500)
        response = await tx_hash_by_pointers(pointers, request.app)
        status = 200
    except APIException as err:
        status = err.status
        response = {"error_code": err.err_code,
                    "message": err.message,
                    "details": err.details}
    except Exception as err:
        if request.app["debug"]:
            log.error(str(traceback.format_exc()))
        else:
            log.error(str(err))
    finally:
        return web.json_response(response, dumps=json.dumps, status = status)
