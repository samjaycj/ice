from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from ICE.serializers import CRMBBPackageChangeSerializer
import oracledb
import requests
import logging
import json
logger = logging.getLogger(__name__)

class CRMBBPackageChange(APIView):
    def post(self, request):
        serializer = CRMBBPackageChangeSerializer(data=request.data)
        if serializer.is_valid():
            source = serializer.validated_data['source']
            bb_id = serializer.validated_data['bb_id']
            new_package = serializer.validated_data['new_package']

            logger.info(f"Received API call: source={source}, bb_id={bb_id}, new_package={new_package}")

            # Data enrichment
            crm_data = self.query_crm_data(bb_id)
            if not crm_data:
                logger.warning(f"No CRM data found for bb_id={bb_id}")
                return Response({"error": "CRM data not found for the given number"}, status=404)

            asset_number = crm_data["AssetNumber"]
            asset_integration_id = crm_data["AssetIntegrationId"]
            account_id = crm_data["AccountId"]
            old_package = crm_data["bbpackage"]

            # Transform into CRM payload
            payload = self.build_crm_payload(source, new_package, old_package, asset_number, asset_integration_id, account_id)
            logger.debug(f"Constructed CRM payload: {json.dumps(payload, indent=2)}")

            # SEND TO CRM ENDPOINT
            crm_url = "http://172.25.17.192:8085/api/v1.0/service/modifyorder_uat2"
            headers = {
                "Content-Type": "application/json",
            }

            try:
                crm_response = requests.post(crm_url, json=payload, headers=headers, timeout=300)
                logger.debug(f"CRM response status: {crm_response.status_code}")
                logger.debug(f"CRM response body: {crm_response.text}")
                crm_response.raise_for_status()
                crm_json = crm_response.json()

                # Check for CRM business logic error
                error_msg = crm_json.get("ModifyOrder_Output", {}).get("Error_spcMessage", "")
                if error_msg:
                    logger.warning(f"CRM returned error: {error_msg}")
                    return Response({
                        "status": "crm_error",
                        "message": error_msg
                    }, status=400)

                # ✅ Success
                logger.info(f"CRM request successful for bb_id={bb_id}")
                return Response({
                    "status": "success",
                    "crm_response": crm_json
                })

            except requests.exceptions.RequestException as e:
                logger.error(f"CRM request failed: {e}")
                return Response({
                    "status": "crm_api_failure",
                    "message": str(e)
                }, status=502)
            
        logger.error("Invalid API input")
        return Response(serializer.errors, status=400)

    def query_crm_data(self, bb_id):
        try:
            connection = oracledb.connect(
                user="S011117",
                password="slt#123456",
                dsn="172.25.18.118:1521/crmuat"
                # dsn="prxd10-scan:1521/crmprod"
            )
            cursor = connection.cursor()

            # SQL Query
            query = """
            SELECT DISTINCT 
                a.ASSET_NUM ASSET_NUMBER,
                e.BILL_ACCNT_ID ACCOUNT_ID,
                a.INTEGRATION_ID ASSET_INTEGRATION_ID,
                e.SERIAL_NUM BB_ID,
                b.CHAR_VAL BB_PACKAGE_NAME,
                c.NAME PRODUCT_NAME,
                d.NAME PROM_NAME
            FROM 
                siebel.s_asset a,
                siebel.s_asset_xa b,
                siebel.s_prod_int c,
                siebel.s_prod_int d,
                siebel.s_asset e
            WHERE 
                e.PAR_ASSET_ID IS NULL
                AND e.PROD_ID = c.ROW_ID
                AND e.PROMOTION_ID = d.ROW_ID
                AND a.INTEGRATION_ID = e.PROM_INTEG_ID
                AND e.ROW_ID = b.ASSET_ID
                AND b.ATTR_NAME IN ('BB_Package_Name')
                AND e.STATUS_CD <> 'Inactive'
                AND a.STATUS_CD <> 'Inactive'
                AND e.SERIAL_NUM = :bb_id
            """

            cursor.execute(query, {"bb_id": bb_id})
            row = cursor.fetchone()

            if row:
                return {
                    "AssetNumber": row[0],
                    "AccountId": row[1],
                    "AssetIntegrationId": row[2],
                    "BB_ID": row[3],
                    "bbpackage": row[4],
                    "ProductName": row[5],
                    "PromotionName": row[6]
                }
            else:
                return None
        except Exception as e:
            print("Oracle DB error:", e)
            return None
        finally:
            try:
                cursor.close()
                connection.close()
            except:
                pass


    def build_crm_payload(self, source, new_package, old_package, asset_number, asset_integration_id, account_id):
        return {
            "ModifyOrder_Input": {
                "Mode": "Async",
                "AssetNumber": asset_number,
                "AssetIntegrationId": asset_integration_id,
                "AccountId": account_id,
                "listOfSltOrderEntryHeadlessIo": {
                    "OrderHeader": {
                        "sLTSourceofRequest": source,
                        "sLTOrderSubType": "Modification",
                        "sLTOrderSubtypeCondition": "Feature modification",
                        "listOfLineItem": {
                            "LineItem": {
                                "product": "BB_SLT BroadBand Service",
                                "sLTConfgrtorOpendFlg": "Y",
                                "actionCode": "Update",
                                "listOfLineItemAttribute": {
                                    "LineItemAttribute": [
                                        {
                                            "displayName": "BB_Package_Name",
                                            "name": "BB_Package_Name",
                                            "cfgStateCode": "User Requested Item",
                                            "value": new_package,
                                            "actionCode": "Update"
                                        },
                                        {
                                            "displayName": "BB Package Category",
                                            "name": "BB Package Category",
                                            "cfgStateCode": "User Requested Item",
                                            "value": "Volume Based"
                                        }
                                    ]
                                },
                                "LineItem": [
                                    {
                                        "product": "BB Package Name",
                                        "cfgStateCode": "User Requested Item",
                                        "LineItem": [
                                            {
                                                "product": new_package,
                                                "prodItemId": "1-826BLY",
                                                "productPortId": "1-82588V",
                                                "cfgStateCode": "User Requested Item",
                                                "deliveryStatus": "Add",
                                                "listOfLineItemAttribute": {
                                                    "LineItemAttribute": [
                                                        {
                                                            "displayName": "slt_temp_attr",
                                                            "name": "slt_temp_attr",
                                                            "cfgStateCode": "User Requested Item",
                                                            "value": new_package
                                                        }
                                                    ]
                                                }
                                            },
                                            {
                                                "product": old_package,
                                                "cfgStateCode": "Engine Picked",
                                                "deliveryStatus": "Delete"
                                            }
                                        ]
                                    }
                                ]
                            }
                        }
                    }
                }
            }
        }
