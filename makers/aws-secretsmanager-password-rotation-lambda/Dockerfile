ARG SOURCE_IMAGE=public.ecr.aws/lambda/python:3.13.2026.11.05.19
FROM ${SOURCE_IMAGE}

LABEL org.opencontainers.image.title="aws-sm-password-rotation-lambda" \
      org.opencontainers.image.description="AWS Secrets Manager Password Rotation Lambda" \
      org.opencontainers.image.vendor="Textbook Project" \
      org.opencontainers.image.licenses="BSD-3-Clause" \
      org.opencontainers.image.documentation="https://github.com/tilinin-com/textbook-project/tree/master/docs" \
      org.opencontainers.image.authors="Pavlo Tilinin <pavlo.tilinin@gmail.com>"

COPY files/requirements.txt "${LAMBDA_TASK_ROOT}/"

RUN pip install --root-user-action=ignore --no-cache-dir -r "${LAMBDA_TASK_ROOT}/requirements.txt"

RUN curl -o /etc/pki/tls/global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem

COPY files/lambda_function.py "${LAMBDA_TASK_ROOT}/"
CMD ["lambda_function.lambda_handler"]
