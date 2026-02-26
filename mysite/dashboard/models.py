from django.db import models

class Supervisor(models.Model):
    """
    Almacena la información de un supervisor para evitar duplicados y
    facilitar las búsquedas.
    """
    nombre = models.CharField(max_length=150, unique=True, help_text="Nombre completo del supervisor")

    def __str__(self):
        return self.nombre

    class Meta:
        verbose_name = "Supervisor"
        verbose_name_plural = "Supervisores"


class RegistroViaje(models.Model):
    """
    Representa la unidad de trabajo principal: una línea, en una fecha y turno
    específicos, con sus supervisores y métricas.
    """
    # --- Campos para identificar el registro ---
    fecha = models.DateField(help_text="Fecha del viaje")
    ruta = models.CharField(max_length=255, help_text="Nombre de la ruta o línea")
    # El "turno" como lo mencionaste. Ej: "Mañana", "Tarde", "Nocturno"
    turno = models.CharField(max_length=50, help_text="Turno de la jornada")

    # --- RELACIÓN CLAVE ---
    # Este es el campo más importante para tu requerimiento.
    # Un ManyToManyField crea una relación de "varios a varios", permitiendo
    # que un RegistroViaje tenga múltiples Supervisores asociados.
    supervisores = models.ManyToManyField(
        Supervisor,
        related_name="registros",
        blank=True, # Permite que un registro pueda no tener supervisores asignados
        help_text="Supervisores asignados a este turno"
    )

    # --- Otros campos de interés del CSV ---
    # (He seleccionado algunos, se pueden añadir más si es necesario)
    vehiculo_real = models.CharField(max_length=50, blank=True, null=True)
    pasajeros = models.PositiveIntegerField(default=0, help_text="Cantidad total de pasajeros")
    km_realizado = models.DecimalField(max_digits=8, decimal_places=2, default=0.0)

    def __str__(self):
        # Esto ayudará a identificar los registros en el panel de administración de Django
        return f"{self.ruta} | {self.fecha} ({self.turno})"

    class Meta:
        # Definimos una restricción para que no se pueda crear más de un
        # registro para la misma combinación de fecha, ruta y turno.
        unique_together = ('fecha', 'ruta', 'turno')
        verbose_name = "Registro de Viaje"
        verbose_name_plural = "Registros de Viajes"
