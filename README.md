# ameowzon-backend

## 1. 프로젝트 한줄 소개

스마트폰 사용 로그 기반 위험 상태를 감지하고, 친구에게 알림을 전달하기 위한 Python/FastAPI 백엔드 포트폴리오 프로젝트입니다.

![ameowzon-backend architecture](architecture.png)

## Backend Highlights

- DynamoDB TransactWriteItems 기반 Transactional Outbox Pattern 적용
- Conditional Update 기반 Outbox 이벤트 선점 처리
- Push Worker 기반 비동기 알림 처리
- DynamoDB 기반 이벤트 상태 추적
- AWS EKS 배포 환경 구성
- SQS 기반 Critical Event 전달

## 2. 내가 한 일

- 메시지, 하트, 디바이스 토큰 저장을 위한 FastAPI Backend API를 구현했습니다.
- DynamoDB 테이블을 사용해 메시지, 하트, 디바이스 토큰, Outbox 이벤트를 저장했습니다.
- API 요청 처리와 푸시 알림 전송을 분리하기 위해 Outbox 기반 알림 구조를 구성했습니다.
- Push Worker가 Outbox 이벤트를 폴링하고 FCM으로 알림을 전송한 뒤 상태를 갱신하는 흐름을 구현했습니다.
- Docker 이미지와 AWS EKS/ECR 배포 예시 매니페스트를 구성했습니다.
- inference service에서 S3 기반 일일 상태 동기화, DynamoDB 상태 업데이트, SQS 기반 Critical Event 전달 흐름을 구성했습니다.

## 3. 핵심 문제

데이터 저장과 푸시 알림 전송이 하나의 API 요청 안에서 강하게 결합되면, 데이터 저장은 성공했지만 푸시 전송은 실패하거나 반대로 푸시 처리 중 예외가 API 응답에 영향을 줄 수 있습니다. 이 구조는 알림 신뢰성과 데이터 일관성을 떨어뜨리고, 실패한 알림을 추적하거나 재시도하기 어렵게 만듭니다.

## 4. 해결 방식

이 프로젝트는 API 책임과 푸시 전송 책임을 분리하기 위해 DynamoDB 기반 Outbox 패턴을 사용합니다.

- 메시지 API는 메시지 데이터와 Outbox 이벤트를 DynamoDB TransactWriteItems로 함께 저장합니다.
- 하트 API는 별도 하트 도메인 데이터를 저장하지 않고, 알림 전송을 위한 `PUSH_SEND` Outbox 이벤트를 생성합니다.
- Push Worker는 `PENDING` 또는 `RETRY` 상태의 Outbox 이벤트를 폴링합니다.
- Worker는 대상 사용자의 FCM 토큰을 조회하고 FCM 알림을 전송합니다.
- 전송 결과에 따라 Outbox 이벤트 상태를 `SENT`, `RETRY`, `FAILED`로 업데이트합니다.
- 실패한 알림은 `attempt_count`, `next_retry_at`, `last_error`를 통해 추적하고 재시도할 수 있습니다.

## 5. 결과

- 메시지 저장과 알림 이벤트 기록을 트랜잭션으로 묶어 이벤트 누락 가능성 감소
- API 요청과 FCM 전송 책임 분리
- 실패 이벤트 추적 가능
- 재시도 가능한 구조 확보
- 조건부 상태 변경을 통해 여러 Worker가 같은 이벤트를 중복 처리할 가능성 감소
- API와 Worker 분리를 통해 알림 처리부를 독립적으로 확장할 수 있는 구조 확보
- 이벤트 상태(PENDING → PROCESSING → SENT/RETRY/FAILED) 추적 가능


## Architecture

### Message / Heart Flow

```text
Client
-> Message Service API
-> DynamoDB Messages / Hearts
-> DynamoDB OutboxEvents
-> Push Worker
-> FCM
-> Outbox status update
```

메시지 API는 메시지 데이터와 `PUSH_SEND` Outbox 이벤트를 함께 저장합니다. 하트 API는 별도 하트 도메인 저장 없이 `PUSH_SEND` Outbox 이벤트를 생성하며, Push Worker가 Outbox 이벤트를 읽어 FCM 전송을 담당합니다. Push Worker는 Outbox 이벤트를 읽어 FCM 전송을 담당합니다.

### Critical Alert Flow

```text
Critical Event API
-> Critical Snapshot
-> SQS
-> Emergency Agent
-> CRITICAL_ALERT OutboxEvents
-> Push Worker
-> FCM
```

현재 포트폴리오 코드에서 Critical Event API는 사용자를 긴급 상태로 표시하고, 긴급 스냅샷을 저장하며, Emergency Agent가 소비할 SQS 메시지를 적재합니다. Critical Event API가 최종 `CRITICAL_ALERT` Outbox 이벤트를 직접 생성하지는 않습니다.

Emergency Agent는 외부 컴포넌트입니다.

## Main Components

- **Message Service API**: 메시지, 하트, 디바이스 토큰 API를 제공합니다.
- **Inference Service API**: 일일 상태 동기화와 Critical Event API를 제공합니다.
- **Push Worker**: DynamoDB Outbox 이벤트를 폴링하고 FCM 알림을 전송합니다.
- **DynamoDB**: 도메인 데이터, 사용자 상태, 디바이스 토큰, Outbox 이벤트를 저장합니다.
- **SQS**: Critical Event를 Emergency Agent로 전달하는 큐 역할을 합니다.
- **FCM**: 모바일 클라이언트에 푸시 알림을 전달합니다.
- **Kubernetes Manifests**: EKS 배포를 설명하기 위한 포트폴리오 예시 매니페스트입니다.

## Outbox Event Model

Outbox 이벤트는 DynamoDB에 저장되며, Push Worker가 상태 기반으로 조회하고 처리합니다.

| Field | Description |
| --- | --- |
| `event_id` | 이벤트 식별자 |
| `event_type` | 이벤트 종류. 현재 포트폴리오에서 중요한 값은 `PUSH_SEND`, `CRITICAL_ALERT`, `STATE_REFRESH`입니다. |
| `status` | 처리 상태. `PENDING`, `PROCESSING`, `RETRY`, `SENT`, `FAILED` 중 하나입니다. |
| `attempt_count` | 전송 시도 횟수 |
| `next_retry_at` | 다음 재시도 가능 시각 |
| `payload` | FCM 전송 또는 상태 새로고침에 필요한 데이터 |
| `last_error` | 마지막 실패 사유 |

Push Worker는 `status-index` GSI를 통해 `PENDING` 및 `RETRY` 이벤트를 조회하고, 이벤트를 `PROCESSING`으로 선점한 뒤 FCM을 전송합니다. 전송 결과에 따라 이벤트는 `SENT`, `RETRY`, 또는 `FAILED`로 갱신됩니다.
여러 Worker가 같은 이벤트를 조회할 수 있기 때문에, 실제 처리 전에는 DynamoDB `ConditionExpression`으로 `PENDING` 또는 재시도 가능한 `RETRY` 상태의 이벤트만 `PROCESSING`으로 변경합니다. 조건 변경에 성공한 Worker만 FCM 전송을 수행하고, 조건 실패 시 해당 이벤트는 건너뜁니다.

## Why API and Worker are separated

- API 응답이 FCM 전송 지연이나 실패에 직접 묶이지 않습니다.
- FCM 장애가 도메인 데이터 저장 자체를 깨뜨리지 않습니다.
- 실패한 알림을 Outbox 상태와 에러 메시지로 추적할 수 있습니다.
- 재시도 정책을 Worker 쪽에서 독립적으로 다룰 수 있습니다.
- API는 데이터 저장, Worker는 알림 전달이라는 책임이 분리됩니다.

## Why Outbox Polling?

이 프로젝트는 고처리량 스트리밍보다 알림 이벤트의 상태 추적과 재시도 가능성이 더 중요했습니다.  
따라서 별도의 메시징 플랫폼을 추가하기보다 DynamoDB Outbox 테이블과 Push Worker polling 구조를 선택했습니다.

이 구조는 현재 포트폴리오 규모에서 운영 부담이 작고, 각 이벤트의 처리 상태를 직접 확인하기 쉽습니다.  
향후 이벤트 양이 증가하거나 여러 소비자 그룹이 필요한 구조로 확장된다면 Kafka 같은 메시징/스트리밍 플랫폼 도입을 검토할 수 있습니다.

## Why DynamoDB?

- 메시지
- 디바이스 토큰
- Outbox 이벤트

모두 Key 기반 조회가 많았습니다.

스키마 변경 부담이 적고
단순 이벤트 저장에 적합하다고 판단하였습니다.

## Troubleshooting

### Issue 1. Message / Worker AWS Profile Runtime Issue

**Problem**
EKS에 배포한 `push-worker`가 계속 재시작되며 `CrashLoopBackOff` 상태가 되었습니다.
또한 `msg-service`에서는 Swagger를 통해 `POST /messages` API를 호출했을 때 500 에러가 발생했습니다.

**Log**

```text
Back-off restarting failed container push-worker
botocore.exceptions.ProfileNotFound: The config profile (<local-aws-profile>) could not be found
```

```text
POST /messages 500
botocore.exceptions.ProfileNotFound: The config profile (<local-aws-profile>) could not be found
```

**Cause**
컨테이너 내부에서 `boto3`가 로컬 개발 환경용 `AWS_PROFILE=<local-aws-profile>` 프로필을 참조하고 있었습니다.
하지만 EKS Pod 환경에는 로컬 AWS CLI profile이 존재하지 않기 때문에 애플리케이션이 AWS 자격증명을 찾지 못하고 실패했습니다.

또한 `AWS_PROFILE=""`처럼 빈 문자열로 설정하는 것은 프로필을 사용하지 않는다는 의미가 아니라, 빈 문자열 이름의 프로필을 찾으려 할 수 있어 같은 문제가 반복될 수 있었습니다.

**Solution**
실행 중인 Deployment에서 로컬 profile 관련 환경변수를 제거했습니다.

```bash
kubectl set env deployment/push-worker -n default AWS_PROFILE- AWS_DEFAULT_PROFILE-
kubectl set env deployment/msg-service -n default AWS_PROFILE- AWS_DEFAULT_PROFILE-
```

이후 로컬 profile 의존성을 제거한 이미지를 새 태그로 재빌드/푸시하고, Deployment가 새 이미지를 사용하도록 반영했습니다.

```bash
docker build -f services/message_service/Dockerfile.worker \
  -t <aws-account-id>.dkr.ecr.<region>.amazonaws.com/push-worker:<tag> .

docker push <aws-account-id>.dkr.ecr.<region>.amazonaws.com/push-worker:<tag>

kubectl set image deployment/push-worker -n default \
  push-worker=<aws-account-id>.dkr.ecr.<region>.amazonaws.com/push-worker:<tag>

kubectl rollout status deployment/push-worker -n default
```

```bash
docker build -f services/message_service/Dockerfile.msg \
  -t <aws-account-id>.dkr.ecr.<region>.amazonaws.com/msg-service:<tag> .

docker push <aws-account-id>.dkr.ecr.<region>.amazonaws.com/msg-service:<tag>

kubectl set image deployment/msg-service -n default \
  msg-service=<aws-account-id>.dkr.ecr.<region>.amazonaws.com/msg-service:<tag>

kubectl rollout status deployment/msg-service -n default
```

**Result**
`push-worker`는 `1/1 Running` 상태로 정상화되었고, `msg-service`의 `ProfileNotFound` 원인도 제거되었습니다.

**What I learned**
EKS 런타임에서는 로컬 AWS CLI profile에 의존하면 안 되고, ServiceAccount와 IAM Role 기반의 인증 흐름을 사용해야 한다는 점을 배웠습니다.
또한 같은 원인이 Worker에서는 `CrashLoopBackOff`로, API에서는 `500 Internal Server Error`로 다르게 나타날 수 있기 때문에 로그를 기준으로 공통 원인을 추적하는 것이 중요하다는 점을 경험했습니다.

---

### Issue 2. LoadBalancer External IP Pending

**Problem**
`msg-service`를 Kubernetes `LoadBalancer` 타입으로 배포했지만 `EXTERNAL-IP`가 계속 `<pending>` 상태로 남아 있었습니다.

**Log**

```text
Failed build model due to unable to resolve at least one subnet
(0 match VPC and tags: [kubernetes.io/role/internal-elb])
```

**Cause**
AWS Load Balancer Controller가 서비스를 internal ELB 경로로 평가했지만, VPC subnet tag 조건이 맞지 않아 사용할 수 있는 subnet을 찾지 못했습니다.
또한 Service manifest에 외부 공개용 LoadBalancer를 생성하려는 의도가 annotation으로 명확히 표현되어 있지 않았습니다.

**Solution**
실행 중인 Service에 `internet-facing` LoadBalancer annotation을 적용했습니다.

```bash
kubectl annotate svc msg-service -n default \
  service.beta.kubernetes.io/aws-load-balancer-scheme=internet-facing \
  --overwrite
```

이후 Service 상태를 확인해 ELB DNS가 생성되는지 확인했습니다.

```bash
kubectl get svc msg-service -n default -w
```

재배포 시 설정이 사라지지 않도록 `service.yaml`에도 동일한 annotation을 반영했습니다.

```yaml
apiVersion: v1
kind: Service
metadata:
  name: msg-service
  annotations:
    service.beta.kubernetes.io/aws-load-balancer-scheme: internet-facing
spec:
  type: LoadBalancer
  selector:
    app: msg-service
  ports:
    - port: 8080
      targetPort: 8080
```

**Result**
`EXTERNAL-IP`에 ELB DNS가 생성되었고, 외부에서 서비스 접근이 가능해졌습니다.

**What I learned**
`kubectl annotate` 같은 런타임 변경은 임시 해결책이 될 수 있지만, 재배포 시 설정이 유실될 수 있습니다.
운영 환경에서는 해결한 설정을 Kubernetes manifest에 반영해 같은 상태를 재현할 수 있도록 관리해야 한다는 점을 배웠습니다.

---

### Issue 3. Daily Status Sync AWS Credentials Issue

**Problem**
`inference_service`의 daily status sync 작업에서 S3 접근 시 AWS 자격증명 관련 오류가 발생했습니다.

**Log**

```text
botocore.exceptions.NoCredentialsError: Unable to locate credentials
```

자격증명 주입 문제를 해결한 뒤에는 다음과 같은 인가 문제가 남았습니다.

```text
AccessDenied
```

**Cause**
`NoCredentialsError`는 IAM policy 부족이 아니라, Pod가 AWS 자격증명을 전달받지 못한 인증 전 단계 문제였습니다.
즉, `AWS_ROLE_ARN`, `AWS_WEB_IDENTITY_TOKEN_FILE`, projected token volume 같은 주입값이 Pod에 정상적으로 들어오지 않은 상태였습니다.

반면 자격증명 주입을 복구한 뒤 발생한 `AccessDenied`는 인증은 성공했지만 S3 접근에 필요한 IAM policy가 부족한 인가 단계 문제였습니다.

**Solution**
Pod 내부에 AWS 자격증명 주입값이 존재하는지 확인했습니다.

```text
AWS_ROLE_ARN
AWS_WEB_IDENTITY_TOKEN_FILE
/var/run/secrets/eks.amazonaws.com/serviceaccount
```

이후 ServiceAccount annotation, IAM Role trust policy, Pod의 token volume 설정을 점검했습니다.
자격증명 주입을 복구한 뒤 남은 `AccessDenied`는 필요한 S3 action/resource 권한을 IAM policy에 추가해 해결했습니다.

문제 해결 후에는 수동 Job을 생성해 로그와 S3 산출물을 확인하며 재검증했습니다.

```bash
kubectl create job --from=cronjob/<cronjob-name> <manual-job-name> -n <namespace>
kubectl logs job/<manual-job-name> -n <namespace>
```

**Result**
`NoCredentialsError`는 자격증명 주입 확인 및 복구로 해결되었고, 이후 남은 `AccessDenied`는 필요한 IAM policy를 보강해 해결했습니다.

**What I learned**
AWS 연동 오류를 해결할 때 `NoCredentialsError`와 `AccessDenied`를 구분하는 것이 중요하다는 점을 배웠습니다.

* `NoCredentialsError`: Pod가 AWS 자격증명을 전달받지 못한 인증 전 단계 문제
* `AccessDenied`: 자격증명은 주입되었지만 IAM policy 권한이 부족한 인가 단계 문제

이 구분을 통해 AWS 오류를 볼 때 인증 문제와 인가 문제를 나누어 점검하는 기준을 세울 수 있었습니다.


## Run Guide

실제 클라우드 인증 정보, Firebase 서비스 계정, AWS 계정 ID, SQS URL, S3 버킷 이름, ECR 이미지 URL은 저장소에 포함하지 않습니다. 로컬 실행 전 각 서비스의 `.env.example`을 참고해 `.env`를 준비해야 합니다.

### Message Service API

```bash
uvicorn services.message_service.apps.msg_service.main:app --reload --port 8080
```

### Push Worker

```bash
python -m services.message_service.apps.push_worker.main
```

### Inference Service API

```bash
uvicorn services.inference_service.app.main:app --reload --port 8003
```

### Inference Service DynamoDB Connectivity Check

```bash
python services/inference_service/scripts/check_ddb_connection.py
```

## Repository Structure

```text
.
├── README.md
└── services
    ├── message_service
    │   ├── apps/msg_service
    │   ├── apps/push_worker
    │   ├── deploy/k8s
    │   └── shared
    └── inference_service
        ├── app
        ├── deploy/k8s
        └── scripts
```

## Current Limitations

- 친구 전용 / `ACCEPTED` 검증은 현재 public portfolio 코드에서 활성화되어 있지 않습니다.
- Emergency Agent는 외부 컴포넌트로 가정하며, 이 저장소 정리 작업에서 구현하지 않습니다.
- Kubernetes 매니페스트는 포트폴리오 예시입니다. 실제 배포 전 AWS 계정 ID, IAM ARN, ECR 이미지 URL, S3 버킷, SQS URL, Secret 값을 실제 환경에 맞게 교체해야 합니다.
- 이 저장소는 포트폴리오 목적의 프로젝트이며, 실제 운영 환경에 필요한 모든 요소를 포함하지는 않습니다.
- Kafka는 사용하지 않았습니다. 이벤트 볼륨과 소비자 복잡도가 커질 경우 향후 검토할 수 있습니다.
